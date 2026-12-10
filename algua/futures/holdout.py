"""The blind final exam (PRD §9.2, spec 2026-12-10-volatility-sized-measurement §4).

Research side: ``submit`` copies a reviewed candidate, its kept setting and its research evidence
(sessions, sum and sum of squares of daily R) into the judge's one-way mailbox. An exact duplicate
(same source hash) is accepted once.

Judge side: ``judge`` runs only as the ``algua-judge`` user, which alone reads the sealed store and
has no network. It replays the kept setting once on the sealed window, at actual costs. A pass needs
positive sealed R and t >= 3 over research and sealed sessions together (``screen_v3.exam``). Fewer
than ``MIN_TRADES`` sealed trades is inconclusive.

Full records stay in the judge's private ``verdicts.jsonl``. Others see only pass / fail /
inconclusive per idea (owner) and aggregate counts (``summary.json``, the leak monitor). Research
never learns the numbers.
"""

import hashlib
import importlib.util
import json
import sys
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from algua.futures import cross_market, vol_search
from algua.futures import screen_v3 as v3
from algua.futures.price_partitions import PartitionDates

# Warm-up from 2023-11-26 gives rules their 200-session history; only "validation" is judged.
HOLDOUT = PartitionDates(date(2023, 11, 26), date(2024, 11, 26), date(2026, 11, 26),
                         date(2026, 11, 27))
MIN_TRADES = 30  # owner-confirmed 2026-12-10
JUDGE_VERSION = "holdout-v2"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def submit(inbox: Path, idea_file: Path, exam: dict[str, Any]) -> dict[str, Any]:
    """Queue one candidate (``idea_ledger.exam_inputs``); idempotent on the source hash."""
    source = idea_file.read_text()
    sha = _sha(source)
    inbox.mkdir(parents=True, exist_ok=True)
    target = inbox / f"{sha}.json"
    if target.exists():
        return {"submitted": False, "reason": "duplicate", "sha": sha}
    doc = {"id": idea_file.stem, "sha": sha, "source": source, "exam": exam,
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


def verdict(research: list[float], sealed, trades: int) -> dict[str, Any]:
    if trades < MIN_TRADES:
        return {"verdict": "inconclusive", "trades": trades, "sessions": len(sealed)}
    n, total, squares = research
    result = v3.exam((int(n), total, squares), sealed)
    return {"verdict": "pass" if result.pop("passed") else "fail", **result, "trades": trades,
            "sessions": len(sealed), "net_r": round(float(sealed.sum()), 2)}


def judge(store, inbox: Path, state: Path) -> dict[str, Any]:
    """Score every unjudged submission on the sealed window. Judge user only."""
    from algua.futures.continuation_real import load_sessions
    from algua.futures.intraday_search import contexts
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
        ctx = contexts(sessions, overnight, markets)
        days = [d for d in sorted(sessions) if HOLDOUT.partition(d) == "validation"]
        for doc in todo:
            try:
                m, exam = _load_rule(doc), doc["exam"]
                sealed, trades = vol_search.sealed_exam(
                    sessions, days, m.rule, exam["params"], ctx, exam["converted"])
                v = verdict(exam["research"], sealed, trades)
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
