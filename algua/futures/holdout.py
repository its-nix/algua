"""The blind holdout screen (PRD §9.2, roadmap E1 research-screen scope, funnel spec §5.6).

Research side: ``submit`` copies a reviewed idea file into the judge's one-way mailbox. An exact
duplicate (same source hash) is accepted once.

Judge side: ``judge`` runs only as the ``algua-judge`` user, which alone reads the sealed store
and has no network. It scores every unjudged submission on the sealed window with the unchanged
``evaluate_search`` (simulator, matched random-time control). The bar:
- net profit after costs > 0 at 5% one-sided, by a moving-block bootstrap over sessions (zero-trade
  days included);
- the paired excess over random entries > 0 at the same level, on the same blocks;
- deletion survival over active sessions (``screen.deletion_active``);
- inconclusive with fewer than ``MIN_TRADES`` trades or ``MIN_BLOCKS`` complete blocks.

Full records stay in the judge's private ``verdicts.jsonl``. Others see only pass / fail /
inconclusive per idea (owner) and aggregate counts (``summary.json``, the leak monitor). Research
never learns the numbers.
"""

import hashlib
import importlib.util
import json
import random
import sys
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path
from statistics import mean
from typing import Any

from algua.futures import cross_market
from algua.futures.price_partitions import PartitionDates
from algua.futures.screen import deletion_active

# Warm-up from 2023-11-26 gives rules their 200-session history; only "validation" is judged.
HOLDOUT = PartitionDates(date(2023, 11, 26), date(2024, 11, 26), date(2026, 11, 26),
                         date(2026, 11, 27))
BLOCK, RESAMPLES, ALPHA = 5, 10_000, 0.05
MIN_TRADES, MIN_BLOCKS = 100, 20
JUDGE_VERSION = "holdout-v1"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def submit(inbox: Path, idea_file: Path) -> dict[str, Any]:
    """Queue one idea file for the judge; idempotent on the source hash."""
    source = idea_file.read_text()
    sha = _sha(source)
    inbox.mkdir(parents=True, exist_ok=True)
    target = inbox / f"{sha}.json"
    if target.exists():
        return {"submitted": False, "reason": "duplicate", "sha": sha}
    doc = {"id": idea_file.stem, "sha": sha, "source": source,
           "submitted_at": datetime.now(UTC).isoformat(timespec="seconds")}
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc))
    tmp.replace(target)
    return {"submitted": True, "sha": sha, "id": idea_file.stem}


def _load_rule(doc: dict[str, Any]):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"{doc['id']}.py"
        path.write_text(doc["source"])
        spec = importlib.util.spec_from_file_location(f"holdout_{doc['sha'][:12]}", path)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
    return module


def block_p_value(daily: list[int], seed: int) -> float:
    """One-sided p for mean <= 0: share of moving-block bootstrap means at or below zero."""
    n = len(daily)
    starts = n - BLOCK + 1
    rng = random.Random(seed)
    hits = 0
    for _ in range(RESAMPLES):
        total, count = 0, 0
        while count < n:
            s = rng.randrange(starts)
            chunk = daily[s : s + BLOCK][: n - count]
            total += sum(chunk)
            count += len(chunk)
        hits += total <= 0
    return hits / RESAMPLES


def verdict(net: dict[str, int], control: dict[str, int], trades: int) -> dict[str, Any]:
    days = sorted(net)
    series = [net[d] for d in days]
    excess = [net[d] - control[d] for d in days]
    if trades < MIN_TRADES or len(days) // BLOCK < MIN_BLOCKS:
        return {"verdict": "inconclusive", "trades": trades, "sessions": len(days)}
    p_net = block_p_value(series, seed=261126)
    p_excess = block_p_value(excess, seed=261127)
    checks = {"net_positive": p_net <= ALPHA, "beats_random": p_excess <= ALPHA,
              "deletion_robust": deletion_active(dict(zip(days, series, strict=True)))}
    return {"verdict": "pass" if all(checks.values()) else "fail", "checks": checks,
            "p_net": p_net, "p_excess": p_excess, "trades": trades, "sessions": len(days),
            "net_usd": sum(series) / 100, "mean_usd_per_session": round(mean(series) / 100, 2)}


def judge(store, inbox: Path, state: Path) -> dict[str, Any]:
    """Score every unjudged submission on the sealed window. Judge user only."""
    from algua.futures.continuation_real import load_sessions
    from algua.futures.intraday_search import evaluate_search
    from algua.futures.overnight_context import load_overnight

    state.mkdir(parents=True, exist_ok=True)
    state.chmod(0o711)  # others may open summary.json by name, never list or read verdicts
    record = state / "verdicts.jsonl"
    record.touch(mode=0o600, exist_ok=True)
    done = {json.loads(x)["sha"] for x in record.read_text().splitlines() if x.strip()}
    todo = [json.loads(p.read_text()) for p in sorted(inbox.glob("*.json"))]
    todo = [d for d in todo if d["sha"] not in done]
    if todo:
        sessions, _ = load_sessions(store, HOLDOUT)
        overnight = load_overnight(store, sessions, HOLDOUT)
        markets = cross_market.load(store.data_dir, HOLDOUT.sealed_start) if store else {}
        for doc in todo:
            try:
                m = _load_rule(doc)
                out = evaluate_search(sessions, HOLDOUT, {doc["id"]: (m.rule, m.META["params"],
                                      m.META["source"])}, keep_daily=True, overnight=overnight,
                                      markets=markets)
                part = out["ideas"][doc["id"]]["partitions"]["validation"]
                v = verdict(part["daily_net_cents"], part["daily_control_cents"], part["trades"])
            except Exception as exc:  # noqa: BLE001 - a broken submission is a recorded failure
                v = {"verdict": "error", "error": f"{type(exc).__name__}: {exc}"[:300]}
            row = {"id": doc["id"], "sha": doc["sha"], "judge": JUDGE_VERSION,
                   "judged_at": datetime.now(UTC).isoformat(timespec="seconds"), **v}
            with record.open("a") as fh:
                fh.write(json.dumps(row) + "\n")
    return _publish(record, state)


def _publish(record: Path, state: Path) -> dict[str, Any]:
    rows = [json.loads(x) for x in record.read_text().splitlines() if x.strip()]
    counts = {k: sum(r["verdict"] == k for r in rows)
              for k in ("pass", "fail", "inconclusive", "error")}
    summary = {"judge": JUDGE_VERSION, "judged": len(rows), **counts}
    _write(state / "summary.json", json.dumps(summary), 0o644)
    owner = [{"id": r["id"], "sha": r["sha"][:12], "verdict": r["verdict"]} for r in rows]
    _write(state / "owner.json", json.dumps(owner, indent=1), 0o600)
    return summary


def _write(path: Path, text: str, mode: int) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text)
    tmp.chmod(mode)
    tmp.replace(path)
