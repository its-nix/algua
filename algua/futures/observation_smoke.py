"""Observe a healthy offline desk through working entry, busy minutes and dated expiry."""

import asyncio
from collections.abc import Mapping
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from algua.futures import desk_replay
from algua.futures.journal import Journal, Order, Snapshot, paper_journal
from algua.futures.market import fixture_schedule
from algua.futures.member_observation import Batch, capture
from algua.futures.offline_desk import ACCOUNT, EntryBlocked, Observation, decide
from algua.futures.offline_smoke import fixture_bar

_MINUTE = timedelta(minutes=1)


async def observe_session(day: date, journal: Journal) -> tuple[tuple[Batch, ...], list[str]]:
    session = fixture_schedule().on(day)
    orders: tuple[Order, ...] = ()
    pending = []
    outcomes = []
    loop = asyncio.get_running_loop()
    start = session.entry_cutoff - 4 * _MINUTE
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

            task = group.create_task(capture(bar, clock))
            pending.append(task)
            await asyncio.sleep(0)  # Dispatch observation even if the executor rejects immediately.

            async def collect(batch_task: asyncio.Task[Batch] = task) -> Mapping[str, bytes]:
                return (await batch_task).wires()

            try:
                decision = await decide(journal, bar, collect, latest)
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


def smoke(day: date) -> dict:
    with TemporaryDirectory(prefix="algua-observe-") as folder:
        with paper_journal(Path(folder) / "fixture.sqlite", ACCOUNT) as journal:
            batches, execution = asyncio.run(observe_session(day, journal))
    replay = desk_replay.replay(tuple(b.frame() for b in batches))
    return {
        "mode": "synthetic_offline",
        "evidence_admitted": False,
        "broker_sends": 0,
        "replay_input_sha256": replay.input_sha256,
        "simulator_version": replay.simulator_version,
        "minutes": [
            {
                "close": batch.bar.end.isoformat(),
                "available_at": batch.available_at.isoformat(),
                "members": [
                    {
                        "member": m.member,
                        "request_hex": m.request.hex(),
                        "stdout_hex": m.stdout.hex() if m.stdout is not None else None,
                        "available_at": m.available_at.isoformat(),
                    }
                    for m in batch.members
                ],
                "executor": outcome,
                "replay": attempt.outcome,
                "replay_member": attempt.member,
            }
            for batch, outcome, attempt in zip(batches, execution, replay.attempts, strict=True)
        ],
    }
