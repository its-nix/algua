"""The blind final exam (PRD §9.2): the sealed years, once per idea, by the judge alone.

Research side: ``submit`` puts a reviewed idea, its refined setting, its markets and its research
evidence (sessions, sum and sum of squares of daily R) in the judge's one-way mailbox. The same code
or the same idea name is accepted once.

Judge side: ``judge`` runs as the ``algua-judge`` user, which alone can build and read a panel of
the sealed years and has no network. It scores the idea once with the research engine (rule 10), at
actual costs. A pass needs positive sealed R and t >= 3 over research and sealed sessions
together. Fewer than ``MIN_DAYS`` separate sealed days with a filled trade is inconclusive: several
markets traded on one day are close to one bet.

Full records stay in the judge's private ``verdicts.jsonl``, which also holds the verdicts of the
earlier single-market judge. The owner reads pass / fail / inconclusive per idea, everyone else
aggregate counts (``summary.json``). Research never learns the numbers.
"""

import hashlib
import importlib.util
import json
import sys
import tempfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from algua.funnel.panel import Panel
from algua.funnel.score import Scorer
from algua.markets.specs import SEALED, TRADED
from algua.scoring.exam import exam

END = date(2026, 11, 26)  # first date after the owned sealed data
FIRST = date(2023, 9, 1)  # the judge's panel starts here: over 250 sessions of history
MIN_DAYS = 30
JUDGE_VERSION = "funnel-1"


def submit(inbox: Path, idea: str, source: str, evidence: dict[str, Any]) -> dict[str, Any]:
    """Queue one idea. ``evidence`` holds ``params``, ``markets`` and ``research``."""
    if set(evidence) != {"params", "markets", "research"}:
        raise ValueError("evidence needs exactly params, markets and research")
    if not evidence["markets"] or not set(evidence["markets"]) <= set(TRADED):
        raise ValueError(f"markets must be among {list(TRADED)}")  # a typo would waste the exam
    sha = hashlib.sha256(source.encode()).hexdigest()
    inbox.mkdir(parents=True, exist_ok=True)
    for path in inbox.glob("*.json"):
        if path.stem == sha or _name(path) == idea:
            return {"submitted": False, "reason": "already submitted", "sha": sha, "id": idea}
    doc = {"judge": JUDGE_VERSION, "id": idea, "sha": sha, "source": source, "exam": evidence,
           "submitted_at": datetime.now(UTC).isoformat(timespec="seconds")}
    _write(inbox / f"{sha}.json", json.dumps(doc), 0o644)
    return {"submitted": True, "sha": sha, "id": idea}


def _name(path: Path) -> str | None:
    """The idea a mailbox file names; None when the file cannot be read."""
    try:
        return json.loads(path.read_text()).get("id")
    except (OSError, ValueError, AttributeError):
        return None


def load_rule(source: str):
    """The module of one idea file, from its exact source text."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "idea.py"
        path.write_text(source)
        digest = hashlib.sha256(source.encode()).hexdigest()[:12]
        spec = importlib.util.spec_from_file_location(f"funnel_idea_{digest}", path)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
    return module


def verdict(research: list[float], sealed: np.ndarray, days: int) -> dict[str, Any]:
    """``days`` is the number of separate sealed days with a filled trade."""
    if days < MIN_DAYS:
        return {"verdict": "inconclusive", "days": days, "sessions": len(sealed)}
    n, total, squares = research
    result = exam((int(n), total, squares), sealed)
    return {"verdict": "pass" if result.pop("passed") else "fail", **result, "days": days,
            "sessions": len(sealed), "net_r": round(float(sealed.sum()), 2)}


def judge(panel_path: Path, inbox: Path, state: Path) -> dict[str, Any]:
    """Score every unjudged submission on the sealed window. Judge user only."""
    state.mkdir(parents=True, exist_ok=True)
    state.chmod(0o711)  # others may open summary.json by name, never list or read verdicts
    record = state / "verdicts.jsonl"
    record.touch(mode=0o600, exist_ok=True)
    done = {json.loads(x)["sha"] for x in record.read_text().splitlines() if x.strip()}
    docs, unreadable = _mailbox(inbox)
    todo = [d for d in docs if d["sha"] not in done]
    if todo:
        panel = Panel.load(panel_path, END)
        if not panel.days or panel.days[0] > FIRST + timedelta(days=30) or panel.through != END:
            # Judging on part of the sealed years would spend the idea's one exam.
            raise ValueError(f"the judge's panel must run from {FIRST} through {END}")
        scorer = Scorer(panel)
        for doc in todo:
            row = {"id": doc["id"], "sha": doc["sha"], "judge": JUDGE_VERSION,
                   "judged_at": datetime.now(UTC).isoformat(timespec="seconds"),
                   **_one(scorer, doc)}
            with record.open("a") as fh:
                fh.write(json.dumps(row) + "\n")
    return _publish(record, state) | {"unreadable_submissions": unreadable}


def _mailbox(inbox: Path) -> tuple[list[dict[str, Any]], int]:
    """This judge's submissions, and how many files could not be read. A bad file is left where it
    is and spends no exam; submissions to the earlier judge are not this one's."""
    docs, unreadable = [], 0
    for path in sorted(inbox.glob("*.json")):
        try:
            doc = json.loads(path.read_text())
            if doc.get("judge") != JUDGE_VERSION:
                continue
            if not {"id", "sha", "source", "exam"} <= set(doc) or doc["sha"] != hashlib.sha256(
                    doc["source"].encode()).hexdigest():
                raise ValueError("incomplete or altered submission")
        except (OSError, ValueError, AttributeError):
            unreadable += 1
            continue
        docs.append(doc)
    return docs, unreadable


def _one(scorer: Scorer, doc: dict[str, Any]) -> dict[str, Any]:
    try:
        e = doc["exam"]
        got = scorer.score(load_rule(doc["source"]).rule, e["params"], e["markets"],
                           SEALED, END, restate=False)
        return verdict(e["research"], got.total(), int((got.trades.sum(axis=0) > 0).sum()))
    except Exception as exc:  # noqa: BLE001 - a broken submission is a recorded failure
        return {"verdict": "error", "error": f"{type(exc).__name__}: {exc}"[:300]}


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
