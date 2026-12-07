"""Historical one-slot replay of trusted synthetic bars and captured member replies.

Starts flat with fixture cash and no transfers. Only supplied sessions incur overhead.
Risk is observed at traded minute closes using H3 fills available by that close.
An open position requires a traded close every minute. Intraminute equity paths
and emergency liquidation fills are unavailable from OHLC alone.
Produces no evidence admission or order authority.
"""

import hashlib
import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from itertools import pairwise

from algua.futures import offline_desk, simulator
from algua.futures._journal_evidence import SCHEMA
from algua.futures.account import AccountMark, Stress, assess
from algua.futures.journal import Fee, Fill, Journal, Leg, Order, Snapshot
from algua.futures.market import MES_TICK_SIZE, MinuteBar, closed_minute_cutoff
from algua.futures.offline_desk import EntryBlocked
from algua.futures.simulator import Episode


@dataclass(frozen=True)
class Frame:
    bar: MinuteBar
    # None denotes a price-only minute. An empty response batch is a failed decision.
    replies: tuple[tuple[str, bytes], ...] | None = None

    # When the complete batch was available. Legacy synthetic decisions assume
    # instantaneous collection at close; a price-only minute has no decision clock.
    available_at: datetime | None = None

    def __post_init__(self) -> None:
        observed = self.available_at
        if observed is None and self.replies is not None:
            observed = self.bar.end
        if observed is not None:
            if observed.utcoffset() is None:
                raise ValueError("decision availability requires an explicit timezone")
            object.__setattr__(self, "available_at", observed.astimezone(UTC))
        if self.replies is not None:
            frozen = tuple((member, bytes(wire)) for member, wire in self.replies)
            if len(dict(frozen)) != len(frozen):
                raise ValueError("duplicate member in replay input")
            object.__setattr__(self, "replies", frozen)


@dataclass(frozen=True)
class Attempt:
    close: datetime
    member: str | None
    skipped_priority: tuple[str, ...]
    outcome: str
    episode: Episode | None = None

    @property
    def unresolved_proposals(self) -> bool:
        return self.outcome in {"missing_proposal", "invalid_proposal"}


@dataclass(frozen=True)
class Replay:
    input_sha256: str
    simulator_version: str
    attempts: tuple[Attempt, ...]
    fills: tuple[Fill, ...]


def _trusted(bar: MinuteBar) -> bool:
    return (
        bar.source == offline_desk.BAR_SOURCE
        and bar.contract == bar.session.contract
        and bar.source_timestamp == bar.end
    )


def _episode_prices(bars: tuple[MinuteBar, ...], start: int) -> Iterator[MinuteBar]:
    for index in range(start, len(bars)):
        bar = bars[index]
        if not _trusted(bar):
            raise ValueError("episode price requires a trusted synthetic selected-contract bar")
        yield bar


class _Account:
    """Translate H3 events into account evidence only as each minute closes."""

    def __init__(self, journal: Journal, members: offline_desk.MemberRoster):
        self.members = members
        offline_desk.validate_members(members)
        self.max_cap = max(cap for _, cap in members)
        self.journal = journal
        self.snapshot = Snapshot(offline_desk.ACCOUNT, True, {}, (), (), ())
        self.active: Episode | None = None
        self.legs: tuple[Leg, ...] = ()
        self.expenses = 0
        self.session: date | None = None

    def _advance(self, bar: MinuteBar) -> None:
        episode = self.active
        if episode is None:
            return
        snapshot = self.snapshot
        positions = snapshot.positions.copy()
        fills, fees = list(snapshot.fills), list(snapshot.fees)
        orders = {order.leg.ref: order for order in snapshot.orders}
        terminal = bar.end == episode.terminal_at
        exit_role = {"stop": "S", "target": "L", "force_flat": "T"}.get(episode.outcome)
        for leg in self.legs:
            fill = (
                episode.entry
                if leg.role == "P"
                else (episode.exit if leg.role == exit_role else None)
            )
            if fill is not None and fill.minute == bar.start:
                fills.append(Fill(leg.ref, leg.ref, fill.ticks, len(fills) + 1))
                fees.append(Fee(leg.ref, int(simulator._FEE * 100)))
                qty = positions.get(leg.contract, 0) + leg.side
                if qty:
                    positions[leg.contract] = qty
                else:
                    positions.pop(leg.contract)
                orders[leg.ref] = Order(leg, "filled", leg.ref)
            elif terminal and orders[leg.ref].status == "working":
                orders[leg.ref] = Order(leg, "cancelled", leg.ref)
        self.snapshot = Snapshot(
            snapshot.account, True, positions, tuple(orders.values()), tuple(fills), tuple(fees)
        )
        if terminal:
            self.active = None

    def mark(self, bar: MinuteBar) -> tuple[AccountMark, tuple[str, ...]]:
        # Local import: session accounting also consumes Replay.
        from algua.futures.observation_accounting import SCHEDULED_OVERHEAD_CENTS

        self._advance(bar)
        session = bar.session.trade_date
        stamp = int(bar.end.timestamp())
        if session != self.session:
            # The prior session ended flat. Establish today's opening before
            # booking its scheduled expense, even on an idle fixture session.
            opening = AccountMark.from_fills(
                self.journal,
                snapshot=self.snapshot,
                session=session,
                at=int(bar.start.timestamp()),
                opening_cash=offline_desk.OPENING_EQUITY,
                net_transfers=0,
                outside_costs=self.expenses,
                marks={},
            )
            assess(self.journal, opening, Stress(0, 0, 0, 0, 0), now=opening.at, max_age=0)
            self.session = session
            self.expenses += SCHEDULED_OVERHEAD_CENTS
        marks = (
            {offline_desk.contract_id(bar.session): int(bar.close / MES_TICK_SIZE)}
            if bar.volume
            else {}
        )
        mark = AccountMark.from_fills(
            self.journal,
            snapshot=self.snapshot,
            session=session,
            at=stamp,
            opening_cash=offline_desk.OPENING_EQUITY,
            net_transfers=0,
            outside_costs=self.expenses,
            marks=marks,
        )
        # The executor's observation stress covers a pending or held contract.
        result = assess(
            self.journal,
            mark,
            Stress(0, self.max_cap, 1000, 120, offline_desk.FIXTURE_MARGIN),
            now=stamp,
            max_age=offline_desk.MAX_MARK_AGE,
        )
        if self.snapshot.positions and "daily" in result.observed:
            raise ValueError("open daily-limit breach requires an unmodeled liquidation fill")
        return mark, result.breaches

    def start(self, episode: Episode, legs: tuple[Leg, ...]) -> None:
        self.active = episode
        self.legs = legs
        self.snapshot = Snapshot(
            self.snapshot.account,
            True,
            {},
            self.snapshot.orders + tuple(Order(leg, "working", leg.ref) for leg in legs),
            self.snapshot.fills,
            self.snapshot.fees,
        )


def replay(
    frames: tuple[Frame, ...],
    *,
    members: offline_desk.MemberRoster = offline_desk.MEMBERS,
    stop_at_unresolved: bool = False,
) -> Replay:
    """Start flat and replay every captured decision, including failed and busy attempts."""
    bars = tuple(frame.bar for frame in frames)
    if any(a.end >= b.end for a, b in pairwise(bars)):
        raise ValueError("replay bars must be in strictly increasing order")
    priority = {member: rank for rank, (member, _) in enumerate(members)}
    inputs = []
    for frame in frames:
        wires = None
        if frame.replies is not None:
            # Unknown members still bind their exact bytes, after all known members.
            ordered = sorted(
                frame.replies, key=lambda item: (priority.get(item[0], len(priority)), item[0])
            )
            wires = [(member, wire.hex()) for member, wire in ordered]
        inputs.append((asdict(frame.bar), frame.available_at, wires))
    wire = json.dumps(
        (members, inputs), default=str, sort_keys=True, separators=(",", ":")
    ).encode()
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(SCHEMA)
        account = _Account(Journal(db, offline_desk.ACCOUNT), members)
        attempts = _decisions(account, frames, bars, stop_at_unresolved)
    return Replay(
        hashlib.sha256(wire).hexdigest(), simulator.VERSION, tuple(attempts), account.snapshot.fills
    )


def _decisions(
    account: _Account,
    frames: tuple[Frame, ...],
    bars: tuple[MinuteBar, ...],
    stop_at_unresolved: bool,
) -> list[Attempt]:
    attempts = []
    for i, frame in enumerate(frames):
        bar = frame.bar
        if not _trusted(bar):
            if frame.replies is None or account.active is not None:
                raise ValueError("expected a trusted synthetic selected-contract price bar")
            attempts.append(Attempt(bar.end, None, (), "invalid_bar"))
            continue
        mark, breaches = account.mark(bar)
        if frame.replies is None:
            continue
        try:
            if not bar.volume:
                raise EntryBlocked(
                    "invalid_bar", "expected a trusted traded selected-contract close"
                )
            observed = frame.available_at
            assert observed is not None
            if observed < bar.end:
                raise EntryBlocked("stale_bar", "decision minute has not closed")
            # This fixture starts collection at close, subject to the executor's
            # initial gates. A busy or cutoff decision never waits for replies.
            if not bar.session.allows_entry(bar.end):
                raise EntryBlocked("entry_cutoff", "session entry window closed")
            if breaches:
                raise EntryBlocked("account_limit", ", ".join(breaches))
            if account.active is not None:
                raise EntryBlocked("exposure", "slot occupied")
            if closed_minute_cutoff(observed) != bar.end:
                raise EntryBlocked("stale_bar", "decision superseded during collection")
            ordered = offline_desk.ordered_replies(dict(frame.replies), account.members)
            winner, skipped = offline_desk.rank_proposals(ordered, bar.contract.symbol, bar.end)
        except EntryBlocked as exc:
            attempts.append(Attempt(bar.end, None, (), exc.code))
            # Only reached proposal collection after all state and clock gates passed.
            if stop_at_unresolved and attempts[-1].unresolved_proposals:
                break
            continue
        if winner is None:
            attempts.append(Attempt(bar.end, None, (), "flat"))
            continue
        member, proposal = winner
        try:
            legs = offline_desk.stage_proposal(
                account.journal,
                proposal,
                bar.session,
                offline_desk.contract_id(bar.session),
                mark,
                int(observed.timestamp()),
                margin_cents=offline_desk.FIXTURE_MARGIN,
            )
        except EntryBlocked as exc:
            attempts.append(Attempt(bar.end, None, (), exc.code))
            continue
        following = _episode_prices(bars, i + 1)
        episode = simulator.simulate(member, proposal, bar, following)
        account.start(episode, legs)
        attempts.append(Attempt(bar.end, member, skipped, episode.outcome, episode))
    return attempts
