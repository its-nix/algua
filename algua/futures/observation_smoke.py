"""Observe a healthy offline desk through working entry, busy minutes and dated expiry."""

import asyncio
from collections.abc import Mapping
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from algua.futures import desk_replay, observation_record, offline_desk
from algua.futures.journal import Journal, Order, Snapshot, paper_journal
from algua.futures.market import fixture_schedule
from algua.futures.member_observation import Batch, capture
from algua.futures.observation_accounting import session_accounting
from algua.futures.offline_desk import ACCOUNT, EntryBlocked, Observation, decide
from algua.futures.offline_smoke import fixture_bar

_MINUTE = timedelta(minutes=1)


async def observe_session(
    day: date, journal: Journal, *, members: offline_desk.MemberRoster = offline_desk.MEMBERS
) -> tuple[tuple[Batch, ...], list[str]]:
    session = fixture_schedule().on(day)
    orders: tuple[Order, ...] = ()
    pending = []
    outcomes = []
    loop = asyncio.get_running_loop()
    start = observation_record.first_start(session)
    anchor = start + _MINUTE
    origin = loop.time()

    def clock() -> datetime:
        return anchor + timedelta(seconds=loop.time() - origin)

    async with asyncio.TaskGroup() as group:
        while start < session.entry_expiry:
            bar = fixture_bar(session, start)
            # Fast-forward idle fixture time only. Every outstanding worker sees the
            # same clock, including a response that crosses into a later minute.
            anchor = max(bar.end, clock())
            origin = loop.time()
            if bar.end >= session.entry_expiry:
                orders = tuple(replace(o, status="cancelled") for o in orders)
            snap = Snapshot(ACCOUNT, True, {}, orders, (), ())

            def latest(snapshot: Snapshot = snap) -> tuple[int, Observation]:
                stamp = int(clock().timestamp())
                return stamp, Observation(snapshot, stamp, 24000)

            task = group.create_task(capture(bar, clock, members=members))
            pending.append(task)
            await asyncio.sleep(0)  # Dispatch observation even if the executor rejects immediately.

            async def collect(batch_task: asyncio.Task[Batch] = task) -> Mapping[str, bytes]:
                return (await batch_task).wires()

            try:
                decision = await decide(journal, bar, collect, latest, members=members)
            except EntryBlocked as exc:
                outcomes.append(exc.code)
            else:
                orders += tuple(Order(leg, "working", leg.ref) for leg in decision.legs)
                outcomes.append("staged" if decision.legs else "flat")
            # Risk/entry checks have finished. Skip idle time once the batch settles,
            # or deliver the next close on schedule if observation is still running.
            remaining = (bar.end + _MINUTE - clock()).total_seconds()
            await asyncio.wait((task,), timeout=max(0, remaining))
            start = bar.end
    if not journal.reconcile(Snapshot(ACCOUNT, True, {}, orders, (), ())).quiescent:
        raise ValueError("synthetic orders did not expire")
    return tuple(task.result() for task in pending), outcomes


def smoke(
    day: date, save: Path | None = None, *, members: offline_desk.MemberRoster | None = None
) -> dict:
    members = offline_desk.MEMBERS if members is None else members
    with TemporaryDirectory(prefix="algua-observe-") as folder:
        with paper_journal(Path(folder) / "fixture.sqlite", ACCOUNT) as journal:
            batches, execution = asyncio.run(observe_session(day, journal, members=members))
    policy = observation_record.scoring_policy()
    digest = (
        observation_record.save(save, batches, policy, members=members)
        if save is not None
        else None
    )
    return _report(batches, digest, policy, policy, False, members=members, execution=execution)


def replay_capture(
    path: Path,
    save: Path | None = None,
    *,
    members: offline_desk.MemberRoster | None = None,
    diagnostic_rescore: bool = False,
) -> dict:
    members = offline_desk.MEMBERS if members is None else members
    policy = observation_record.scoring_policy()
    try:
        record = observation_record.load_scored(
            path, policy, members=members, diagnostic_rescore=diagnostic_rescore
        )
    except observation_record.PolicyMismatch as exc:
        raise ValueError(f"{exc}. Use --diagnostic-rescore to score under current policy.") from exc
    report = _report(
        record.batches,
        record.digest,
        record.original_policy,
        policy,
        diagnostic_rescore,
        members=members,
    )
    if save is not None:
        observation_record.publish(save, record)
    return report


def _report(
    batches: tuple[Batch, ...],
    digest: str | None,
    original_policy: observation_record.ScoringPolicy | None,
    policy: observation_record.ScoringPolicy,
    diagnostic_rescore: bool,
    *,
    members: offline_desk.MemberRoster,
    execution: list[str] | None = None,
) -> dict:
    replay = desk_replay.replay(tuple(b.frame() for b in batches), members=members)
    return {
        **({"capture_sha256": digest} if digest is not None else {}),
        "mode": "synthetic_offline",
        "evidence_admitted": False,
        "broker_sends": 0,
        "replay_input_sha256": replay.input_sha256,
        "simulator_version": replay.simulator_version,
        "scoring_mode": "diagnostic_rescore" if diagnostic_rescore else "original",
        "original_policy_status": (
            "unverified"
            if original_policy is None
            else "matched"
            if original_policy == policy
            else "mismatch"
        ),
        "original_scoring_policy": original_policy.model_dump(mode="json")
        if original_policy
        else None,
        "scoring_policy": policy.model_dump(mode="json"),
        "accounting": session_accounting(batches, replay.attempts, members=members),
        "minutes": [
            {
                "close": batch.bar.end.isoformat(),
                "available_at": batch.available_at.isoformat(),
                "members": [observation_record.member_fields(m) for m in batch.members],
                "complete": all(m.complete for m in batch.members),
                **({"executor": execution[i]} if execution is not None else {}),
                "replay": attempt.outcome,
                "replay_member": attempt.member,
            }
            for i, (batch, attempt) in enumerate(zip(batches, replay.attempts, strict=True))
        ],
    }
