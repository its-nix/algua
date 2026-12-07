"""Single-session B5 event service for a local, in-memory Gateway only."""

import asyncio
from collections import Counter
from collections.abc import AsyncIterable, Awaitable, Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from algua.futures import offline_desk
from algua.futures.journal import Leg, Order, Snapshot, paper_journal
from algua.futures.market import MarketSession, MinuteBar, fixture_schedule
from algua.futures.offline_desk import ACCOUNT, EntryBlocked, Observation, decide, observe
from algua.futures.offline_smoke import fixture_bar, fixture_replies


@dataclass
class FakeGateway:
    observation: Observation

    def acknowledge(self, legs: tuple[Leg, ...]) -> None:
        """Echo committed synthetic intents. Fills and terminal reports come from the feed."""
        snapshot = self.observation.snapshot
        orders = tuple(Order(leg, "working", "synthetic/" + leg.ref) for leg in legs)
        self.observation = replace(
            self.observation, snapshot=replace(snapshot, orders=snapshot.orders + orders)
        )

    def close(self, leg: Leg) -> None:
        self.acknowledge((leg,))


@dataclass
class ClosedMinute:
    bar: MinuteBar
    handled: asyncio.Event = field(default_factory=asyncio.Event)


@dataclass
class ServiceResult:
    decisions: Counter[str] = field(default_factory=Counter)
    priority_skips: Counter[str] = field(default_factory=Counter)
    observations: Counter[str] = field(default_factory=Counter)
    staged: int = 0
    quiescent: bool = False


async def serve(
    path: Path,
    session: MarketSession,
    gateway: FakeGateway,
    events: AsyncIterable[ClosedMinute | Observation],
    clock: Callable[[], int],
    collect: Callable[[MinuteBar], Awaitable[Mapping[str, bytes]]],
    *,
    poll_seconds: float = 1,
) -> ServiceResult:
    """Hold one journal lock across startup readback, decisions, account events and timers."""
    if not isfinite(poll_seconds) or poll_seconds <= 0:
        raise ValueError("poll interval must be positive and finite")
    result = ServiceResult()
    pending: set[asyncio.Task[None]] = set()
    with paper_journal(path, ACCOUNT) as journal:

        def readback() -> None:
            try:
                observe(
                    journal,
                    session,
                    gateway.observation,
                    clock(),
                    members=offline_desk.MEMBERS,
                    send_close=gateway.close,
                )
            except EntryBlocked as exc:
                result.observations[exc.code] += 1
                result.quiescent = False
            else:
                result.observations["ok"] += 1
                recovery = journal.last_recovery
                result.quiescent = bool(recovery and recovery.quiescent)

        async def poll() -> None:
            while True:
                await asyncio.sleep(poll_seconds)
                readback()

        async def decision(bar: MinuteBar) -> None:
            if bar.session != session:
                result.decisions["wrong_session"] += 1
                return
            try:
                async with asyncio.timeout(60):
                    selected = await decide(
                        journal,
                        bar,
                        lambda: collect(bar),
                        lambda: (clock(), gateway.observation),
                        members=offline_desk.MEMBERS,
                        send_close=gateway.close,
                    )
            except EntryBlocked as exc:
                result.decisions[exc.code] += 1
            except TimeoutError:
                result.decisions["worker_timeout"] += 1
            else:
                if selected.legs:
                    gateway.acknowledge(selected.legs)
                    result.staged += 1
                    result.priority_skips.update(selected.skipped_priority)
                else:
                    result.decisions["flat"] += 1

        async def handle(event: ClosedMinute) -> None:
            try:
                await decision(event.bar)
            finally:
                event.handled.set()

        readback()
        async with asyncio.TaskGroup() as group:
            timer = group.create_task(poll())
            try:
                async for event in events:
                    if isinstance(event, Observation):
                        gateway.observation = event
                        readback()
                    else:
                        task = group.create_task(handle(event))
                        pending.add(task)
                        task.add_done_callback(pending.discard)
                    # Start this decision before the next buffered callback changes state.
                    await asyncio.sleep(0)
            finally:
                timer.cancel()
                for task in pending:
                    task.cancel()
        readback()
    return result


async def synthetic_loop(day: date, worker_image: str | None = None) -> dict:
    """Three unfilled local episodes; reopen the journal while the first bracket is working."""
    session = fixture_schedule().on(day)
    minute = timedelta(minutes=1)
    first = fixture_bar(session, session.entry_cutoff - 5 * minute)
    busy = fixture_bar(session, first.end)
    second = fixture_bar(session, busy.end)
    third = fixture_bar(session, second.end)
    now = int(first.end.timestamp())
    gateway = FakeGateway(Observation(Snapshot(ACCOUNT, True, {}, (), (), ()), now, 24000))

    # Jump between scripted minutes while elapsed time keeps ticking during a feed/worker stall.
    loop = asyncio.get_running_loop()
    started = loop.time()

    def clock() -> int:
        return now + int(loop.time() - started)

    async def opening():
        event = ClosedMinute(first)
        yield event
        await event.handled.wait()

    def cancelled() -> Observation:
        snapshot = gateway.observation.snapshot
        orders = tuple(replace(order, status="cancelled") for order in snapshot.orders)
        return Observation(replace(snapshot, orders=orders), now, 24000)

    async def restart():
        nonlocal now
        yield ClosedMinute(first)
        now = int(busy.end.timestamp())
        yield replace(gateway.observation, at=now)
        yield ClosedMinute(busy)
        yield cancelled()
        for bar in (second, third):
            now = int(bar.end.timestamp())
            yield replace(gateway.observation, at=now)
            event = ClosedMinute(bar)
            yield event
            await event.handled.wait()
            yield cancelled()

    with TemporaryDirectory(prefix="algua-b5-loop-") as temp:
        folder = Path(temp)

        async def proposals(bar: MinuteBar) -> Mapping[str, bytes]:
            with TemporaryDirectory(dir=folder) as inputs:
                return await fixture_replies(bar, Path(inputs), worker_image)

        path = folder / "journal.sqlite"
        start = await serve(path, session, gateway, opening(), clock, proposals)
        if start.staged != 1:
            raise ValueError(f"first fixture bracket missing: {dict(start.decisions)}")
        resumed = await serve(path, session, gateway, restart(), clock, proposals)
        if resumed.staged != 2 or not resumed.quiescent:
            raise ValueError(f"resumed fixture failed: {resumed}")
    return {
        "mode": "synthetic_offline",
        "proposal_source": "isolated_fixture_worker" if worker_image else "trusted_wire_fixture",
        "broker_sends": 0,
        "evidence_admitted": False,
        "staged_episodes": start.staged + resumed.staged,
        "quiescent_before_restart": start.quiescent,
        "quiescent": resumed.quiescent,
        "decisions": dict(start.decisions + resumed.decisions),
        "priority_skips": dict(start.priority_skips + resumed.priority_skips),
        "observations": dict(start.observations + resumed.observations),
    }
