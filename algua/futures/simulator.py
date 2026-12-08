"""Offline one-MES episode replay under the frozen H3 synthetic fill assumptions."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from algua.futures.market import MES_TICK_VALUE_USD, MESContract, MinuteBar, mes_price_ticks
from algua.futures.proposal import Proposal

VERSION = "mes-minute-fixture-v2"
# An episode with a per-signal time exit (``simulate(exit_at=...)``) is a new simulator version, so
# its rows are never confused with fixed-bracket rows (futures funnel spec, design rule 5). Without
# ``exit_at`` every episode is byte-identical to ``VERSION``.
TIME_EXIT_VERSION = "mes-minute-time-exit-v1"
# A managed stop (``trail`` or ``breakeven``) is another version; it may also carry a time exit.
MANAGED_STOP_VERSION = "mes-minute-managed-stop-v1"
_FEE = Decimal("0.60")
_TICK_VALUE = MES_TICK_VALUE_USD
STOP_SLIPPAGE_TICKS = 1
TIMED_EXIT_SLIPPAGE_TICKS = 1


@dataclass(frozen=True)
class Fill:
    minute: datetime
    ticks: int


class IncompleteEpisode(ValueError):
    """Price coverage ended before a terminal outcome. Fees cover observed fills only."""

    def __init__(self, message: str, entry: Fill | None = None) -> None:
        super().__init__(message)
        self.entry = entry
        self.fees = _FEE if entry is not None else Decimal(0)


@dataclass(frozen=True)
class Episode:
    row_id: str
    proposal: Proposal
    contract: MESContract
    trade_date: date
    decision_close: datetime
    eligible_at: datetime | None
    entry: Fill | None
    exit: Fill | None
    outcome: str
    terminal_at: datetime
    version: str = VERSION

    @property
    def key(self) -> tuple[str, str]:
        return self.row_id, self.proposal.episode

    @property
    def gross_dollars(self) -> Decimal:
        if self.entry is None or self.exit is None:
            return Decimal(0)
        direction = 1 if self.proposal.side == "long" else -1
        return (self.exit.ticks - self.entry.ticks) * direction * _TICK_VALUE

    @property
    def fees(self) -> Decimal:
        return _FEE * (int(self.entry is not None) + int(self.exit is not None))

    @property
    def net_dollars(self) -> Decimal:
        return self.gross_dollars - self.fees


def simulate(
    row_id: str,
    proposal: Proposal,
    decision: MinuteBar,
    following: Iterable[MinuteBar],
    exit_at: datetime | None = None,
    trail: int | None = None,
    breakeven: int | None = None,
) -> Episode:
    """Consume consecutive selected-contract minutes up to a terminal modeled outcome.

    ``exit_at`` is an optional per-signal time exit, a minute start after the decision. From that
    minute an unfilled entry is cancelled (``expired``) and an open position leaves at the minute's
    open with the timed-exit slippage (``time_exit``), unless the open gaps through the stop. The
    session's 14:55 CT exit still applies when it comes first.

    ``trail`` and ``breakeven`` manage the stop of a filled position, in ticks. After each minute
    the stop ratchets (never loosens) to ``trail`` ticks behind the best price seen, and to the
    entry once the best price is ``breakeven`` ticks in profit. The best price of a minute is its
    high (low for a short), or only its close on the fill minute when the open did not fill, the
    same conservative path the target uses. A moved stop applies from the next minute, so a
    minute never both raises and hits its own stop.
    """
    session = decision.session
    if not row_id or not proposal.episode:
        raise ValueError("row and signal identities required")
    if decision.contract != session.contract or proposal.contract != session.contract.symbol:
        raise ValueError("signal must use the session-selected dated contract")
    if not decision.volume:
        raise ValueError("decision minute has no trades")

    if exit_at is not None and exit_at <= decision.end:
        raise ValueError("time exit must come after the decision minute")
    if any(v is not None and (type(v) is not int or v <= 0) for v in (trail, breakeven)):
        raise ValueError("trail and breakeven must be positive integer ticks")
    managed = trail is not None or breakeven is not None
    version = MANAGED_STOP_VERSION if managed else VERSION if exit_at is None else TIME_EXIT_VERSION
    eligible = None
    entry = None

    def finish(outcome: str, terminal_at: datetime, exit_fill: Fill | None = None) -> Episode:
        return Episode(
            row_id,
            proposal,
            session.contract,
            session.trade_date,
            decision.end,
            eligible,
            entry,
            exit_fill,
            outcome,
            terminal_at,
            version=version,
        )

    limit, stop, target = proposal.entry_ticks, proposal.stop_ticks, proposal.target_ticks
    if proposal.side == "flat" and (limit, stop, target) == (None, None, None):
        return finish("flat", decision.end)
    if type(limit) is not int or type(stop) is not int or type(target) is not int:
        raise ValueError("integer bracket ticks required")
    long = proposal.side == "long"
    if not (
        (long and 0 < stop < limit < target < 2**31)
        or (proposal.side == "short" and 0 < target < limit < stop < 2**31)
    ):
        raise ValueError("invalid MES bracket")
    if not session.allows_entry(decision.end):
        return finish("cutoff", decision.end)

    eligible = decision.end
    cursor = eligible
    minutes = iter(following)
    while cursor < session.flat_check:
        if entry is None and cursor >= session.entry_expiry:
            return finish("expired", session.entry_expiry)
        if entry is None and exit_at is not None and cursor >= exit_at:
            return finish("expired", cursor)
        bar = next(minutes, None)
        if bar is None or bar.start != cursor:
            raise IncompleteEpisode(f"missing or out-of-order episode minute at {cursor}", entry)
        if bar.session != session or bar.contract != session.contract:
            raise ValueError("episode minute changed session or contract")
        cursor = bar.end
        if not bar.volume:
            continue

        opening, high, low = (mes_price_ticks(p) for p in (bar.open, bar.high, bar.low))
        held_at_open = entry is not None
        early = exit_at is not None and bar.start >= exit_at and bar.start < session.timed_exit
        timed = early or bar.start >= session.timed_exit
        if held_at_open and not timed and (opening > target if long else opening < target):
            return finish("target", bar.end, Fill(bar.start, target))
        if entry is None:
            through = low < limit if long else high > limit
            if not through:
                continue
            entry = Fill(bar.start, limit)
            held_at_open = opening < limit if long else opening > limit

        adverse = opening if timed else (low if long else high)
        stop_hit = adverse <= stop if long else adverse >= stop
        if stop_hit:
            price = (
                min(opening, stop) - STOP_SLIPPAGE_TICKS
                if long
                else max(opening, stop) + STOP_SLIPPAGE_TICKS
            )
            return finish("stop", bar.end, Fill(bar.start, price))
        if timed:
            slip = -TIMED_EXIT_SLIPPAGE_TICKS if long else TIMED_EXIT_SLIPPAGE_TICKS
            outcome = "time_exit" if early else "force_flat"
            return finish(outcome, bar.end, Fill(bar.start, opening + slip))

        favorable = (high if long else low) if held_at_open else mes_price_ticks(bar.close)
        target_crossed = favorable > target if long else favorable < target
        if target_crossed:
            return finish("target", bar.end, Fill(bar.start, target))
        if managed:
            stop = _ratchet(stop, favorable, limit, long, trail, breakeven)

    raise IncompleteEpisode("unable to establish flat by the session deadline", entry)


def _ratchet(
    stop: int, best: int, entry: int, long: bool, trail: int | None, breakeven: int | None
) -> int:
    """Tighten a stop toward ``best`` by the trail and break-even rules; never loosen it."""
    sign = 1 if long else -1
    levels = [stop]
    if trail is not None:
        levels.append(best - sign * trail)
    if breakeven is not None and (best - entry) * sign >= breakeven:
        levels.append(entry)
    return max(levels) if long else min(levels)
