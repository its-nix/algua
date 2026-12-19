"""The blind final exam (PRD §9.2): the sealed years, once per idea, by the judge alone.

Research side: ``submit`` puts a reviewed idea, its refined setting, its markets and its research
evidence (sessions, sum and sum of squares of daily R) in the judge's one-way mailbox. The same code
or the same idea name is accepted once.

Judge side: ``judge`` runs as the ``algua-judge`` user, which alone can build and read a panel of
the sealed years and has no network. It scores the idea once with the research engine (rule 10), at
actual costs, under the exam rule ``RULE`` (``algua.scoring.exam.RULES``), and every verdict
names its rule. Fewer than ``MIN_DAYS`` separate sealed days with a filled trade is inconclusive:
several markets traded on one day are close to one bet.

Full records stay in the judge's private ``verdicts.jsonl``, which also holds the verdicts of the
earlier single-market judge. The owner reads pass / fail / inconclusive per idea, everyone else
aggregate counts (``summary.json``). Research never learns the numbers.

Only the idea's own faults (code that does not load, raises, looks ahead or runs past ``LIMIT``)
use up its exam as an ``error``. A fault of the judge or its data records nothing, so the exam is
still there afterwards. If the whole process is killed, for memory say, the submission it was on
goes to the back of the queue (``started.txt``); after ``MAX_KILLS`` such ends it is an ``error``.

The idea's code runs as the judge, and its research evidence goes in the record (the pooled rule of
past verdicts needs it), so the judge touches only what has been reviewed: the ``ticket`` of the
whole submission must be in ``approved.txt``, in the judge's private folder, which research cannot
write.
"""

import hashlib
import importlib.util
import json
import math
import os
import signal
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from algua.funnel.panel import Panel
from algua.funnel.score import IdeaFault, Rule, Scorer
from algua.markets.specs import SEALED, TRADED
from algua.scoring.exam import POOLED, RULES, sealed_rule

END = date(2026, 11, 26)  # first date after the owned sealed data
FIRST = date(2023, 9, 1)  # the judge's panel starts here: over 250 sessions of history
ENDS = {"HG": date(2026, 1, 1)}  # owned data that stops before END
MAX_GAP = timedelta(days=10)  # longer without a session means missing files
MAX_KILLS = 3
MIN_DAYS = 30
LIMIT = 600  # seconds for one idea; an ordinary one takes a few
BUDGET = 2700  # start no idea later than this in one run: the service is stopped after 3600
JUDGE_VERSION = "funnel-1"
# The exam rule applied now: the sealed sessions alone at t 2.00, the bar the preregistered
# fake-idea run chose (docs/research/2026-12-18-exam-sealed-only-result.md). A verdict already
# given keeps the rule that gave it (rule 5).
RULE = sealed_rule(2.0)


def submit(inbox: Path, idea: str, source: str, evidence: dict[str, Any]) -> dict[str, Any]:
    """Queue one idea. ``evidence`` holds ``params``, ``markets`` and ``research``."""
    _check_evidence(evidence)
    if not isinstance(idea, str) or not idea:
        raise ValueError("an idea needs a name")
    sha = hashlib.sha256(source.encode()).hexdigest()
    inbox.mkdir(parents=True, exist_ok=True)
    for path in inbox.glob("*.json"):
        if {sha, idea} & _names(path):
            return {"submitted": False, "reason": "already submitted", "sha": sha, "id": idea}
    doc = {"judge": JUDGE_VERSION, "id": idea, "sha": sha, "source": source, "exam": evidence,
           "submitted_at": datetime.now(UTC).isoformat(timespec="seconds")}
    _write(inbox / f"{ticket(doc)}.json", json.dumps(doc), 0o644)
    return {"submitted": True, "sha": sha, "id": idea, "ticket": ticket(doc)}


def ticket(doc: dict[str, Any]) -> str:
    """What a reviewer approves: the hash of the name, the code and the evidence together."""
    parts = {k: doc[k] for k in ("id", "source", "exam")}
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def _check_evidence(evidence: Any) -> None:
    """Refuse evidence the judge could not score."""
    if not isinstance(evidence, dict) or set(evidence) != {"params", "markets", "research"}:
        raise ValueError("evidence needs exactly params, markets and research")
    params, markets, research = (evidence[k] for k in ("params", "markets", "research"))
    if not isinstance(params, dict) or not all(
            isinstance(k, str) and type(v) is int for k, v in params.items()):
        raise ValueError("params must map names to whole numbers")
    if not isinstance(markets, list | tuple) or not markets or not all(
            isinstance(m, str) and m in TRADED for m in markets) or len(set(markets)) < len(
            markets):
        raise ValueError(f"markets must be among {list(TRADED)}, each once")
    if not isinstance(research, list | tuple) or len(research) != 3 or not all(
            type(x) in (int, float) and math.isfinite(x) for x in research) or (
            research[0] < 2 or research[0] != int(research[0]) or research[2] <= 0):
        raise ValueError("research must be sessions (2 or more), sum and sum of squares of daily R")


def _names(path: Path) -> set[str]:
    """The idea and the code hash a mailbox file holds; empty when the file cannot be read."""
    try:
        doc = json.loads(path.read_text())
        return {x for x in (doc.get("id"), doc.get("sha")) if isinstance(x, str)}
    except Exception:  # noqa: BLE001 - whatever is wrong with it, it names nothing
        return set()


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


def verdict(research: list[float], sealed: np.ndarray, days: int, rule: str | None = None
            ) -> dict[str, Any]:
    """``days`` is the number of separate sealed days with a filled trade. ``rule`` names the
    exam rule, ``RULE`` unless given: a past verdict is worked out again with its own."""
    rule = RULE if rule is None else rule
    if days < MIN_DAYS:
        return {"verdict": "inconclusive", "rule": rule, "days": days, "sessions": len(sealed)}
    n, total, squares = research
    result = RULES[rule]((int(n), total, squares), sealed)
    return {"verdict": "pass" if result.pop("passed") else "fail", "rule": rule, **result,
            "days": days, "sessions": len(sealed), "net_r": round(float(sealed.sum()), 2)}


def judge(panel_path: Path, inbox: Path, state: Path) -> dict[str, Any]:
    """Score every unjudged submission on the sealed window. Judge user only."""
    state.mkdir(parents=True, exist_ok=True)
    state.chmod(0o711)  # others may open summary.json by name, never list or read verdicts
    record = state / "verdicts.jsonl"
    record.touch(mode=0o600, exist_ok=True)
    rows = [json.loads(x) for x in record.read_text().splitlines() if x.strip()]
    taken = {r["sha"] for r in rows} | {r["id"] for r in rows}
    docs, unreadable = _mailbox(inbox)
    started = state / "started.txt"
    tries = started.read_text().split() if started.exists() else []
    approved = state / "approved.txt"
    reviewed = set(approved.read_text().split()) if approved.exists() else set()
    unreviewed = 0
    todo = []
    for doc in sorted(docs, key=lambda d: d["submitted_at"]):  # one exam per code and per name
        if taken & {doc["sha"], doc["id"]}:
            continue
        if ticket(doc) not in reviewed:
            unreviewed += 1
            continue
        taken |= {doc["sha"], doc["id"]}
        todo.append(doc)
    todo.sort(key=lambda d: tries.count(d["sha"]))
    begun = time.monotonic()
    faults = []
    if todo:
        panel = Panel.load(panel_path, END)
        _check_coverage(panel)
        scorer = Scorer(panel)
        for doc in todo:
            if time.monotonic() - begun > BUDGET:
                break  # the next run goes on from here
            if tries.count(doc["sha"]) >= MAX_KILLS:
                got = {"verdict": "error", "error": f"ended the judge {MAX_KILLS} times"}
            else:
                _write(started, "\n".join([*tries, doc["sha"]]), 0o600)
                got = {}
                try:
                    got = _one(scorer, doc)
                except Exception as exc:  # noqa: BLE001 - the judge's fault, reported below
                    faults.append(type(exc).__name__)  # the message could hold sealed values
                    if isinstance(exc, MemoryError):  # counts as ending the judge
                        tries.append(doc["sha"])
                _write(started, "\n".join(tries), 0o600)  # it did not end the judge
                if not got:
                    continue
            row = {"id": doc["id"], "sha": doc["sha"], "judge": JUDGE_VERSION,
                   "judged_at": datetime.now(UTC).isoformat(timespec="seconds"), "rule": RULE,
                   **got}
            _append(record, json.dumps(row) + "\n")
    summary = _publish(record, state, {"unreadable_submissions": unreadable,
                                       "waiting_for_review": unreviewed})
    if faults:
        raise RuntimeError(f"{len(faults)} submissions not judged, judge fault: {sorted(faults)}")
    return summary


def _check_coverage(panel: Panel) -> None:
    """Refuse a panel with any part of the years missing: it would spend the ideas' one exam."""
    if panel.through != END:
        raise ValueError(f"the judge's panel must run from {FIRST} through {END}")
    for market, contract in panel.contract.items():
        end = min(ENDS.get(market, END), END)
        here = [d for d, c in zip(panel.days, contract, strict=True) if c > 0 and d < end]
        marks = [FIRST, *here, end]
        for a, b in zip(marks, marks[1:], strict=False):
            if b - a > MAX_GAP:
                raise ValueError(f"the judge's panel has no {market} between {a} and {b}")


def _mailbox(inbox: Path) -> tuple[list[dict[str, Any]], int]:
    """This judge's submissions, and how many files could not be read. A bad file is left where it
    is and spends no exam; submissions to the earlier judge are not this one's."""
    docs, unreadable = [], 0
    for path in sorted(inbox.glob("*.json")):
        try:
            if not path.is_file():  # a pipe would keep the judge waiting
                raise ValueError("not a file")
            doc = json.loads(path.read_text())
            if doc.get("judge") != JUDGE_VERSION:
                continue
            texts = [doc.get(k) for k in ("id", "sha", "source", "submitted_at")]
            if not all(isinstance(x, str) for x in texts):
                raise ValueError("incomplete submission")
            if doc["sha"] != hashlib.sha256(doc["source"].encode()).hexdigest():
                raise ValueError("altered submission")
            _check_evidence(doc.get("exam"))
        except Exception:  # noqa: BLE001 - research can write here: no file may stop the judge
            unreadable += 1
            continue
        docs.append(doc)
    return docs, unreadable


def _one(scorer: Scorer, doc: dict[str, Any]) -> dict[str, Any]:
    e = doc["exam"]
    try:
        with _limit(LIMIT):
            rule = _rule(doc["source"])
            got = scorer.score(rule, e["params"], e["markets"], SEALED, END, restate=False)
    except IdeaFault as exc:
        return {"verdict": "error", "error": f"{type(exc).__name__}: {exc}"[:300]}
    return verdict(e["research"], got.total(), int((got.trades.sum(axis=0) > 0).sum()))


def _rule(source: str) -> Rule:
    try:
        return load_rule(source).rule
    except (MemoryError, OSError):  # the machine's fault, not the idea's
        raise
    except (Exception, SystemExit) as exc:
        raise IdeaFault(f"does not load: {type(exc).__name__}: {exc}") from exc


@contextmanager
def _limit(seconds: float) -> Iterator[None]:
    def stop(*_: object) -> None:
        raise IdeaFault(f"ran longer than {seconds} seconds")

    before = signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, seconds, 1)  # again each second, if the idea swallows it
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


def _publish(record: Path, state: Path, queue: dict[str, int]) -> dict[str, Any]:
    rows = [json.loads(x) for x in record.read_text().splitlines() if x.strip()]
    counts = {k: sum(r["verdict"] == k for r in rows)
              for k in ("pass", "fail", "inconclusive", "error")}
    by_rule: dict[str, dict[str, int]] = {}
    for r in rows:  # this judge named no rule before versioning: it was the pooled one
        name = r.get("rule") or (POOLED if r.get("judge") == "funnel-1" else "earlier judge")
        by_rule.setdefault(name, dict.fromkeys(counts, 0))[r["verdict"]] += 1
    summary = {"judge": JUDGE_VERSION, "rule": RULE, "judged": len(rows), **counts,
               "by_rule": by_rule, **queue}
    _write(state / "summary.json", json.dumps(summary), 0o644)
    owner = [{"id": r["id"], "sha": r["sha"][:12], "verdict": r["verdict"]} for r in rows]
    _write(state / "owner.json", json.dumps(owner, indent=1), 0o600)
    return summary


def _append(path: Path, line: str) -> None:
    """One write, on the disk before anything else happens: a kill leaves no half line."""
    fd = os.open(path, os.O_WRONLY | os.O_APPEND)
    try:
        os.write(fd, line.encode())
        os.fsync(fd)
    finally:
        os.close(fd)


def _write(path: Path, text: str, mode: int) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    tmp.touch(mode=0o600)  # never readable by others while it is written
    tmp.write_text(text)
    tmp.chmod(mode)
    tmp.replace(path)
