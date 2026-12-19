"""The blind final exam (PRD §9.2): the sealed years, once per idea, by the judge alone. A tagged
idea, built from outside material, is held for a forward exam instead (``funnel.forward``).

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

The idea's code runs as the judge and its research evidence is kept with the verdict, so the judge
touches only what has been reviewed: the ``ticket`` of the whole submission must be in
``approved.txt``, in the judge's private folder, which research cannot write.
"""

import hashlib
import importlib.util
import json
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

from algua.funnel import forward
from algua.funnel.engine import VERSION as ENGINE
from algua.funnel.mailbox import append as _append
from algua.funnel.mailbox import check_evidence as _check_evidence
from algua.funnel.mailbox import names
from algua.funnel.mailbox import read as _read
from algua.funnel.mailbox import write as _write
from algua.funnel.panel import Panel
from algua.funnel.score import IdeaFault, Rule, Scorer
from algua.markets.specs import SEALED
from algua.scoring.exam import MIN_DAYS, POOLED, RULES, VERDICTS, sealed_rule, tally

END = date(2026, 11, 26)  # first date after the owned sealed data
FIRST = date(2023, 9, 1)  # the judge's panel starts here: over 250 sessions of history
ENDS = {"HG": date(2026, 1, 1)}  # owned data that stops before END
MAX_GAP = timedelta(days=10)  # longer without a session means missing files
MAX_KILLS = 3
LIMIT = 600  # seconds for one idea; an ordinary one takes a few
BUDGET = 2700  # start no idea later than this in one run: the service is stopped after 3600
# funnel-2: rules also see ``Day.events`` and ``Day.month_end``. funnel-3 (2026-12-19): a tagged
# idea's forward exam (``funnel.forward``); a blind one scores as before.
JUDGE_VERSION = "funnel-3"
TAKES = ("funnel-1", "funnel-2", JUDGE_VERSION)  # an earlier rule scores the same here
RULE = sealed_rule(1.65)  # owner, 2026-12-19; docs/research/2026-12-18-exam-sealed-only-result.md


def submit(inbox: Path, idea: str, source: str, evidence: dict[str, Any], desk_ready: bool,
           hold: dict[str, str] | None = None) -> dict[str, Any]:
    """Queue one idea. ``evidence`` holds ``params``, ``markets`` and ``research``. ``desk_ready``:
    whether the paper desk can place its entries; recorded beside the ticket, never in it.
    ``hold``: a tagged idea's forward hold, its ledger's freeze time; in the ticket."""
    _check_evidence(evidence)
    if hold is not None:
        forward.check(hold)
    if not isinstance(idea, str) or not idea:
        raise ValueError("an idea needs a name")
    sha = hashlib.sha256(source.encode()).hexdigest()
    inbox.mkdir(parents=True, exist_ok=True)
    for path in inbox.glob("*.json"):
        if {sha, idea} & names(path):
            return {"submitted": False, "reason": "already submitted", "sha": sha, "id": idea}
    doc = {"judge": JUDGE_VERSION, "engine": ENGINE, "desk_ready": desk_ready, "id": idea,
           "sha": sha, "source": source, "exam": evidence,
           "submitted_at": datetime.now(UTC).isoformat(timespec="seconds")} | (
               {} if hold is None else {"forward": hold})
    _write(inbox / f"{ticket(doc)}.json", json.dumps(doc), 0o644)
    return {"submitted": True, "sha": sha, "id": idea, "ticket": ticket(doc),
            "desk_ready": desk_ready}


def ticket(doc: dict[str, Any]) -> str:
    """What a reviewer approves: the hash of the name, the code, the evidence and a hold."""
    parts = {k: doc[k] for k in ("id", "source", "exam", "forward") if k in doc}
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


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


def verdict(research: list[float], sealed: np.ndarray, days: int, rule: str = RULE
            ) -> dict[str, Any]:
    """``days``: separate sealed days with a filled trade. ``rule``: a past verdict's own rule."""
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
    docs, unreadable = _read(inbox, TAKES)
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
    faults, given = [], set()
    if todo:
        panel = Panel.load(panel_path, END)
        _check_coverage(panel)
        scorers = {END: Scorer(panel)}  # and the forward panel, once a tagged idea needs it
        for doc in todo:
            if time.monotonic() - begun > BUDGET:
                break  # the next run goes on from here
            if "forward" in doc and not forward.due(doc, END):
                continue  # waiting: no session after its freeze is owned yet
            if tries.count(doc["sha"]) >= MAX_KILLS:
                got = {"verdict": "error", "error": f"ended the judge {MAX_KILLS} times"}
            else:
                _write(started, "\n".join([*tries, doc["sha"]]), 0o600)
                got = {}
                try:
                    got = _one(_scorer(scorers, panel_path, doc), doc)
                except Exception as exc:  # noqa: BLE001 - the judge's fault, reported below
                    faults.append(type(exc).__name__)  # the message could hold sealed values
                    if isinstance(exc, MemoryError):  # counts as ending the judge
                        tries.append(doc["sha"])
                _write(started, "\n".join(tries), 0o600)  # it did not end the judge
                if not got:
                    continue
            row = {"id": doc["id"], "sha": doc["sha"], "judge": JUDGE_VERSION, "engine": ENGINE,
                   "judged_at": datetime.now(UTC).isoformat(timespec="seconds"),
                   "rule": forward.RULE if "forward" in doc else RULE, **got}
            _append(record, json.dumps(row) + "\n")
            given.add(doc["sha"])
    waiting = [d for d in todo if "forward" in d and d["sha"] not in given]
    summary = _publish(record, state, {"unreadable_submissions": unreadable,
                                       "waiting_for_review": unreviewed}, waiting)
    if faults:
        raise RuntimeError(f"{len(faults)} submissions not judged, judge fault: {sorted(faults)}")
    return summary


def _scorer(scorers: dict[date, Scorer], panel_path: Path, doc: dict[str, Any]) -> Scorer:
    """The sealed exam's scorer, or for a tagged idea one on the panel through ``forward.OWNED``."""
    end = forward.OWNED if "forward" in doc else END
    if end not in scorers:
        panel = Panel.load(panel_path, end)
        _check_coverage(panel, end)  # short: a judge fault, so the hold waits and spends nothing
        scorers[end] = Scorer(panel)
    return scorers[end]


def _check_coverage(panel: Panel, through: date | None = None) -> None:
    """Refuse a panel with any part of the years missing: it would spend the ideas' one exam."""
    through = through or END
    if panel.through != through:
        raise ValueError(f"the judge's panel must run from {FIRST} through {through}")
    for market, contract in panel.contract.items():
        end = min(ENDS.get(market, through), through)
        here = [d for d, c in zip(panel.days, contract, strict=True) if c > 0 and d < end]
        marks = [FIRST, *here, end]
        for a, b in zip(marks, marks[1:], strict=False):
            if b - a > MAX_GAP:
                raise ValueError(f"the judge's panel has no {market} between {a} and {b}")


def _one(scorer: Scorer, doc: dict[str, Any]) -> dict[str, Any]:
    """Its verdict; for a tagged idea with too few forward sessions, nothing yet (waiting)."""
    e, ahead = doc["exam"], "forward" in doc
    first, end = forward.window(doc, END) if ahead else (SEALED, END)
    try:
        with _limit(LIMIT):
            rule = _rule(doc["source"])
            got = scorer.score(rule, e["params"], e["markets"], first, end, restate=False)
    except IdeaFault as exc:
        return {"verdict": "error", "error": f"{type(exc).__name__}: {exc}"[:300]}
    daily, days = got.total(), int((got.trades.sum(axis=0) > 0).sum())
    if ahead and days < MIN_DAYS:
        return forward.short(doc, END, days, len(daily))
    return verdict(e["research"], daily, days, forward.RULE if ahead else RULE)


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


def _publish(record: Path, state: Path, queue: dict[str, int], waiting: list[dict[str, Any]]
             ) -> dict[str, Any]:
    rows = [json.loads(x) for x in record.read_text().splitlines() if x.strip()]
    counts = {k: sum(r["verdict"] == k for r in rows)
              for k in VERDICTS}
    named = tally(rows, lambda r: POOLED if r.get("judge") in TAKES else "earlier judge")
    summary = {"judge": JUDGE_VERSION, "rule": RULE, "judged": len(rows), **counts,
               "by_rule": named, **queue, "forward": forward.counts(rows, len(waiting))}
    _write(state / "summary.json", json.dumps(summary), 0o644)
    owner = [{"id": r["id"], "sha": r["sha"][:12], "verdict": r.get("verdict", "waiting")}
             for r in [*rows, *waiting]]
    _write(state / "owner.json", json.dumps(owner, indent=1), 0o600)
    return summary
