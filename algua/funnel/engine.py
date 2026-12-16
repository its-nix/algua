"""Replay one trade on a market's minutes, with the desk's fill and cost rules.

The fill rules are those of ``algua.futures.simulator``, on integer arrays and for any market of
the panel: the entry is a limit at the decision minute's close and fills from the next minute only
when price trades through it; a minute that touches both stop and target counts as the stop; a
target fills only when traded through. The last decision minute is 14:43, an unfilled entry is
cancelled at 14:50 and an open position leaves at 14:55. Nothing happens in a minute without a
trade.

Costs are those of the contract in ``TRADED[market].costed``: its fee on each side, and its tick as
slippage on a stop or a timed exit, twice that outside the market's main hours.
"""

from dataclasses import dataclass

import numpy as np

from algua.funnel.panel import MINUTES, index
from algua.markets.specs import SPECS, TRADED

LAST_DECISION = index(14, 43)
EXPIRY, TIMED_EXIT = index(14, 50), index(14, 55)
SLIPPED = ("stop", "time_exit", "force_flat")


@dataclass(frozen=True)
class Trade:
    """One entry: decided on minute ``index``; distances are in the market's ticks."""

    index: int
    side: int  # +1 long, -1 short
    stop: int
    target: int
    market: str = "SP"
    exit_index: int | None = None  # leave (or cancel the entry) at this minute's open
    trail: int | None = None  # keep the stop this far behind the best price since the fill
    breakeven: int | None = None  # move the stop to the entry once this far in profit

    def __post_init__(self) -> None:
        if self.market not in TRADED:
            raise ValueError(f"unknown market {self.market}")
        for name in ("index", "side", "stop", "target", "exit_index", "trail", "breakeven"):
            value = getattr(self, name)
            if value is None and name in ("exit_index", "trail", "breakeven"):
                continue
            if isinstance(value, bool) or not isinstance(value, int | np.integer):
                raise ValueError(f"{name} must be a whole number")
        if self.side not in (1, -1):
            raise ValueError("side must be 1 or -1")
        if not 0 <= self.index < MINUTES:
            raise ValueError("index must be a minute of the session")
        for name in ("stop", "target", "trail", "breakeven"):
            value = getattr(self, name)
            if value is not None and value <= 0:
                raise ValueError(f"{name} must be a positive number of ticks")
        if self.exit_index is not None and not self.index + 1 < self.exit_index < MINUTES:
            raise ValueError("exit_index must be at least index + 2 and inside the session")


@dataclass(frozen=True)
class Fill:
    """What happened. Prices are ticks before slippage; minutes are grid columns."""

    outcome: str  # target, stop, time_exit, force_flat, expired or cutoff
    over: int  # the first minute at which the next trade may be decided is ``over - 1``
    entry_minute: int | None = None
    entry: int = 0
    exit_minute: int | None = None
    exit: int = 0


def replay(bars: np.ndarray, trade: Trade) -> Fill:
    """Play ``trade`` forward on one session of one market, (MINUTES, 5) ticks and volume."""
    i, long, sign = trade.index, trade.side > 0, trade.side
    if not bars[i, 4]:
        raise ValueError("the decision minute has no trades")
    if i > LAST_DECISION:
        return Fill("cutoff", i + 1)
    limit = int(bars[i, 3])
    stop = limit - sign * trade.stop
    target = limit + sign * (trade.target if long else min(trade.target, limit - 1))
    leave = TIMED_EXIT if trade.exit_index is None else min(trade.exit_index, TIMED_EXIT)
    entered: int | None = None
    price = limit
    for k, (opening, high, low, close, volume) in enumerate(bars[i + 1 :].tolist(), start=i + 1):
        if entered is None and k >= EXPIRY:
            return Fill("expired", EXPIRY)
        if entered is None and trade.exit_index is not None and k >= trade.exit_index:
            return Fill("expired", k)
        if not volume:
            continue
        price = close
        timed, held = k >= leave, entered is not None
        if held and not timed and (opening - target) * sign > 0:
            return Fill("target", k + 1, entered, limit, k, target)
        if entered is None:
            if not (low < limit if long else high > limit):
                continue
            entered = k
            held = (opening - limit) * sign < 0  # filled at the open, so the whole minute counts
        adverse = opening if timed else low if long else high
        if (adverse - stop) * sign <= 0:
            worst = min(opening, stop) if long else max(opening, stop)
            return Fill("stop", k + 1, entered, limit, k, worst)
        if timed:
            early = trade.exit_index is not None and trade.exit_index < TIMED_EXIT
            return Fill("time_exit" if early else "force_flat", k + 1, entered, limit, k, opening)
        best = (high if long else low) if held else close
        if (best - target) * sign > 0:
            return Fill("target", k + 1, entered, limit, k, target)
        if trade.trail is not None:
            moved = best - sign * trade.trail
            stop = max(stop, moved) if long else min(stop, moved)
        if trade.breakeven is not None and (best - limit) * sign >= trade.breakeven:
            stop = max(stop, limit) if long else min(stop, limit)
    if entered is None:
        return Fill("expired", MINUTES)
    # Nothing traded after 14:55: leave at the last price, slipped as at night.
    return Fill("force_flat", MINUTES, entered, limit, None, price)


def cost_ticks(market: str, fill: Fill) -> float:
    """Fees and slippage of a filled trade, in the market's own ticks."""
    traded = TRADED[market]
    costed = SPECS[traded.costed]
    fees = 2 * costed.fee / costed.point_usd / traded.tick
    if fill.outcome not in SLIPPED:
        return fees
    lo, hi = traded.main
    main = fill.exit_minute is not None and index(0, lo) <= fill.exit_minute < index(0, hi)
    return fees + (1 if main else 2) * costed.tick / traded.tick


def gross_r(trade: Trade, fill: Fill) -> float:
    """Result before costs, in units of the trade's own planned stop."""
    if fill.entry_minute is None:
        return 0.0
    return trade.side * (fill.exit - fill.entry) / trade.stop


def net_r(trade: Trade, fill: Fill, restate: bool = True) -> float:
    """Result after costs, in units of the trade's own planned stop.

    Research restates costs at one price level per market (``TRADED[market].level``): a fixed cost
    per contract took a larger share when the price was low. They shrink and never grow. The exam
    passes ``restate=False`` and pays actual costs.
    """
    if fill.entry_minute is None:
        return 0.0
    traded = TRADED[trade.market]
    share = min(fill.entry * traded.tick / traded.level, 1.0) if restate else 1.0
    return gross_r(trade, fill) - cost_ticks(trade.market, fill) * share / trade.stop
