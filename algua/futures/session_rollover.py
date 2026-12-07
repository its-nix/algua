"""Run consecutive B5 sessions on one journal: roll contracts only when flat, alert on trouble."""

from collections.abc import AsyncIterable, Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from algua.futures._journal_evidence import TERMINAL
from algua.futures.journal import Snapshot
from algua.futures.market import MarketSchedule, MarketSession, MESContract, MinuteBar
from algua.futures.offline_desk import ACCOUNT, Observation, contract_id
from algua.futures.offline_smoke import fixture_bar, fixture_replies
from algua.futures.synthetic_service import ClosedMinute, FakeGateway, ServiceResult, serve

Alert = Callable[[str, dict], None]

# Expected outcomes of a healthy desk. Every other block code alerts, including unknown ones.
ROUTINE = frozenset({"ok", "flat", "exposure", "entry_cutoff", "replayed_bar", "stale_bar"})


@dataclass
class RolloverResult:
    sessions: list[dict] = field(default_factory=list)
    stopped: str | None = None


def _no_alert(kind: str, detail: dict) -> None:
    return None


def _counts(snapshot: Snapshot) -> tuple[int, int, int]:
    positions = sum(abs(quantity) for quantity in snapshot.positions.values())
    working = sum(order.status == "working" for order in snapshot.orders)
    unresolved = sum(order.status not in TERMINAL | {"working"} for order in snapshot.orders)
    return positions, working, unresolved


def _resumed_contract(snapshot: Snapshot, session: MarketSession) -> MESContract | None:
    """After a restart, resume only when every open exposure is on today's contract."""
    held = {key for key, quantity in snapshot.positions.items() if quantity} | {
        order.leg.contract for order in snapshot.orders if order.status not in TERMINAL
    }
    return session.contract if held == {contract_id(session)} else None


def _summary(session: MarketSession, result: ServiceResult) -> dict:
    return {
        "trade_date": session.trade_date.isoformat(),
        "contract": session.contract.symbol,
        "staged": result.staged,
        "quiescent": result.quiescent,
        "decisions": dict(result.decisions),
        "observations": dict(result.observations),
    }


async def serve_sessions(
    path: Path,
    schedule: MarketSchedule,
    trade_dates: Iterable[date],
    gateway: FakeGateway,
    events_for: Callable[[MarketSession], AsyncIterable[ClosedMinute | Observation]],
    clock: Callable[[], int],
    collect: Callable[[MinuteBar], Awaitable[Mapping[str, bytes]]],
    *,
    alert: Alert = _no_alert,
    poll_seconds: float = 1,
) -> RolloverResult:
    """Serve each trade date in order. Stop before a session the desk cannot safely open."""
    out = RolloverResult()
    previous: MESContract | None = None

    def stop(kind: str, detail: dict) -> RolloverResult:
        alert(kind, detail)
        out.stopped = kind
        return out

    for day in trade_dates:
        try:
            session = schedule.on(day)
        except ValueError as exc:
            return stop("missing_schedule", {"trade_date": day.isoformat(), "detail": str(exc)})
        if previous is None:  # first session of this process: maybe a restart mid-session
            previous = _resumed_contract(gateway.observation.snapshot, session)
        try:
            contract = schedule.select_contract(
                session.opens_at, previous, *_counts(gateway.observation.snapshot)
            )
        except ValueError as exc:
            return stop(
                "rollover_blocked",
                {"trade_date": day.isoformat(), "to": session.contract.symbol, "detail": str(exc)},
            )
        try:
            result = await serve(
                path, session, gateway, events_for(session), clock, collect,
                poll_seconds=poll_seconds,
            )
        except Exception as exc:  # crash: page the operator, then let the supervisor restart
            alert("service_error", {"trade_date": day.isoformat(), "error": repr(exc)[:300]})
            raise
        summary = _summary(session, result)
        out.sessions.append(summary)
        for source in ("decisions", "observations"):
            for code, count in summary[source].items():
                if code not in ROUTINE:
                    alert(code, {"trade_date": day.isoformat(), "source": source, "count": count})
        if not result.quiescent:
            return stop("not_flat_at_close", summary)
        previous = contract
    return out


async def synthetic_rollover(days: list[date], alert: Alert = _no_alert) -> dict:
    """One unfilled episode per fixture session, cancelled before close, on a single journal."""
    from algua.futures.market import fixture_schedule

    schedule = fixture_schedule()
    first = schedule.on(days[0]) if days else None
    now = int(first.opens_at.timestamp()) if first else 0
    gateway = FakeGateway(Observation(Snapshot(ACCOUNT, True, {}, (), (), ()), now, 24000))

    def clock() -> int:
        return now

    def cancelled() -> Observation:
        snapshot = gateway.observation.snapshot
        orders = tuple(replace(order, status="cancelled") for order in snapshot.orders)
        return Observation(replace(snapshot, orders=orders), now, 24000)

    def events(session: MarketSession) -> AsyncIterable[ClosedMinute | Observation]:
        nonlocal now
        # Fresh account reading at the open, before the service's startup readback.
        now = int(session.opens_at.timestamp())
        gateway.observation = replace(gateway.observation, at=now)
        return _session_feed(session)

    async def _session_feed(session: MarketSession):
        nonlocal now
        bar = fixture_bar(session, session.entry_cutoff - timedelta(minutes=5))
        now = int(bar.end.timestamp())
        yield replace(gateway.observation, at=now)
        event = ClosedMinute(bar)
        yield event
        await event.handled.wait()
        yield cancelled()

    with TemporaryDirectory(prefix="algua-b5-rollover-") as temp:
        folder = Path(temp)

        async def proposals(bar: MinuteBar) -> Mapping[str, bytes]:
            with TemporaryDirectory(dir=folder) as inputs:
                return await fixture_replies(bar, Path(inputs), None)

        result = await serve_sessions(
            folder / "journal.sqlite", schedule, days, gateway, events, clock, proposals,
            alert=alert,
        )
    return {
        "mode": "synthetic_offline",
        "broker_sends": 0,
        "evidence_admitted": False,
        "stopped": result.stopped,
        "sessions": result.sessions,
    }
