"""Offline one-MES episode replay under the frozen H3 synthetic fill assumptions."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from algua.futures.market import MES_TICK_SIZE, MESContract, MinuteBar
from algua.futures.proposal import Proposal

VERSION = "mes-minute-fixture-v2"
_FEE = Decimal("0.60")
_TICK_VALUE = Decimal("1.25")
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


def _ticks(price: Decimal) -> int:
    # H1 already checked exact alignment. Avoid context-dependent Decimal rounding.
    numerator, denominator = price.as_integer_ratio()
    return numerator * MES_TICK_SIZE.as_integer_ratio()[1] // denominator


def simulate(
    row_id: str, proposal: Proposal, decision: MinuteBar, following: Iterable[MinuteBar]
) -> Episode:
    """Consume consecutive selected-contract minutes up to a terminal modeled outcome."""
    session = decision.session
    if not row_id or not proposal.episode:
        raise ValueError("row and signal identities required")
    if decision.contract != session.contract or proposal.contract != session.contract.symbol:
        raise ValueError("signal must use the session-selected dated contract")
    if not decision.volume:
        raise ValueError("decision minute has no trades")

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
            version=VERSION,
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
        bar = next(minutes, None)
        if bar is None or bar.start != cursor:
            raise IncompleteEpisode(f"missing or out-of-order episode minute at {cursor}", entry)
        if bar.session != session or bar.contract != session.contract:
            raise ValueError("episode minute changed session or contract")
        cursor = bar.end
        if not bar.volume:
            continue

        opening, high, low = _ticks(bar.open), _ticks(bar.high), _ticks(bar.low)
        held_at_open = entry is not None
        timed = bar.start >= session.timed_exit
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
            return finish("force_flat", bar.end, Fill(bar.start, opening + slip))

        favorable = (high if long else low) if held_at_open else _ticks(bar.close)
        target_crossed = favorable > target if long else favorable < target
        if target_crossed:
            return finish("target", bar.end, Fill(bar.start, target))

    raise IncompleteEpisode("unable to establish flat by the session deadline", entry)
