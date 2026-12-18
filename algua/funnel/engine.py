"""Replay one trade on a market's minutes, with the desk's fill and cost rules.

The fill rules are those of ``algua.futures.simulator``, on integer arrays and for any market of
the panel. A trade enters one of three ways (``Trade.entry``):

- ``limit`` (the desk's only order): a limit at the decision minute's close, filled from the next
  minute only when price trades through it;
- ``market``: at the open of the next minute with a trade;
- ``stop``: a stop order ``offset`` ticks beyond the decision close in the trade's direction,
  filled when price trades at or through it: at the level, or at the open when the open is already
  past it.

Stop and target count from the fill price. A minute that touches both stop and target counts as the
stop; a target fills only when traded through. The last decision minute is 14:43, an unfilled entry
is cancelled at 14:50 and an open position leaves at 14:55. Nothing happens in a minute without a
trade.

Costs are those of the contract in ``TRADED[market].costed``: its fee on each side, and its tick as
slippage on a stop or a timed exit, twice that outside the market's main hours. A market or stop
entry pays the same slippage again on its fill, on top of any slippage on its exit.

``VERSION`` names this engine. Market and stop entries arrived with ``funnel-engine-2``; a limit
entry is played exactly as in ``funnel-engine-1``. The paper desk places limit entries only
(``DESK_ENTRIES``): an idea with another entry cannot go to paper until the desk can place it.
"""

import ast
from dataclasses import dataclass
from typing import Any

import numpy as np

from algua.funnel.panel import MINUTES, index
from algua.markets.specs import SPECS, TRADED

LAST_DECISION = index(14, 43)
EXPIRY, TIMED_EXIT = index(14, 50), index(14, 55)
SLIPPED = ("stop", "time_exit", "force_flat")
VERSION = "funnel-engine-2"
ENTRIES = ("limit", "market", "stop")
# What the paper desk can place: ``algua.futures.simulator`` and ``ibkr_orders`` enter with a limit
# at the decision close only (rule 10, one code path from test to trade).
DESK_ENTRIES = ("limit",)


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
    entry: str = "limit"  # limit, market or stop: see the module's notes
    offset: int | None = None  # stop entries only: the level, in ticks beyond the decision close

    def __post_init__(self) -> None:
        if self.market not in TRADED:
            raise ValueError(f"unknown market {self.market}")
        if self.entry not in ENTRIES:
            raise ValueError(f"entry must be one of {', '.join(ENTRIES)}")
        if (self.entry == "stop") != (self.offset is not None):
            raise ValueError("a stop entry needs an offset, and only a stop entry has one")
        for name in ("index", "side", "stop", "target", "exit_index", "trail", "breakeven",
                     "offset"):
            value = getattr(self, name)
            if value is None and name in ("exit_index", "trail", "breakeven", "offset"):
                continue
            if isinstance(value, bool) or not isinstance(value, int | np.integer):
                raise ValueError(f"{name} must be a whole number")
        if self.side not in (1, -1):
            raise ValueError("side must be 1 or -1")
        if not 0 <= self.index < MINUTES:
            raise ValueError("index must be a minute of the session")
        for name in ("stop", "target", "trail", "breakeven", "offset"):
            value = getattr(self, name)
            if value is not None and value <= 0:
                raise ValueError(f"{name} must be a positive number of ticks")
        if self.exit_index is not None and not self.index + 1 < self.exit_index < MINUTES:
            raise ValueError("exit_index must be at least index + 2 and inside the session")


@dataclass(frozen=True)
class Fill:
    """What happened. Prices are ticks before slippage; minutes are grid columns. ``entry`` is the
    fill price, from which stop and target count."""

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
    level = limit + sign * trade.offset if trade.offset is not None else limit
    leave = TIMED_EXIT if trade.exit_index is None else min(trade.exit_index, TIMED_EXIT)
    entered: int | None = None
    entry = stop = target = price = limit  # stop and target are set at the fill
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
            return Fill("target", k + 1, entered, entry, k, target)
        # Held at this minute's open, so an open past the stop leaves there. A stop entry filled
        # after the open leaves at its stop: that open came before the fill.
        gap_exit = held
        if entered is None:
            if trade.entry == "limit":
                if not (low < limit if long else high > limit):
                    continue
                held = (opening - limit) * sign < 0  # filled at the open: the whole minute counts
                gap_exit = True  # as in the desk's simulator
            elif trade.entry == "market":
                entry, held = opening, True
            else:
                if ((high if long else low) - level) * sign < 0:
                    continue
                held = (opening - level) * sign >= 0
                entry = opening if held else level
            entered = k
            stop = entry - sign * trade.stop
            target = entry + sign * (trade.target if long else min(trade.target, entry - 1))
            gap_exit = gap_exit or held
        adverse = opening if timed else low if long else high
        if (adverse - stop) * sign <= 0:
            worst = (min(opening, stop) if long else max(opening, stop)) if gap_exit else stop
            return Fill("stop", k + 1, entered, entry, k, worst)
        if timed:
            early = trade.exit_index is not None and trade.exit_index < TIMED_EXIT
            return Fill("time_exit" if early else "force_flat", k + 1, entered, entry, k, opening)
        best = (high if long else low) if held else close
        if (best - target) * sign > 0:
            return Fill("target", k + 1, entered, entry, k, target)
        if trade.trail is not None:
            moved = best - sign * trade.trail
            stop = max(stop, moved) if long else min(stop, moved)
        if trade.breakeven is not None and (best - entry) * sign >= trade.breakeven:
            stop = max(stop, entry) if long else min(stop, entry)
    if entered is None:
        return Fill("expired", MINUTES)
    # Nothing traded after 14:55: leave at the last price, slipped as at night.
    return Fill("force_flat", MINUTES, entered, entry, None, price)


def cost_ticks(market: str, fill: Fill, entry: str) -> float:
    """Fees and slippage of a filled trade, in the market's own ticks. ``entry`` is the trade's: a
    market or stop fill pays its own slippage, on top of any slippage on the exit."""
    traded = TRADED[market]
    costed = SPECS[traded.costed]
    fees = 2 * costed.fee / costed.point_usd / traded.tick
    slipped = _slip(market, fill.exit_minute) if fill.outcome in SLIPPED else 0
    if entry != "limit" and fill.entry_minute is not None:
        slipped += _slip(market, fill.entry_minute)
    if not slipped:
        return fees
    return fees + slipped * costed.tick / traded.tick


def _slip(market: str, minute: int | None) -> int:
    """Ticks of the costed contract slipped on a fill at ``minute``: 1 in main hours, else 2."""
    lo, hi = TRADED[market].main
    return 1 if minute is not None and index(0, lo) <= minute < index(0, hi) else 2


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
    return gross_r(trade, fill) - cost_ticks(trade.market, fill, trade.entry) * share / trade.stop


def entries_in_code(source: str) -> set[str]:
    """Entries an idea's code can ask for, read from its text: every ``entry=`` it passes. One the
    text does not fix (a variable, ``*`` or ``**``, a tenth positional argument) is ``unknown``."""
    found = set()
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "id", getattr(node.func, "attr", None))
        if name == "Trade" and (len(node.args) >= 10
                                or any(isinstance(a, ast.Starred) for a in node.args)):
            found.add("unknown")
        for word in node.keywords:
            if word.arg is None and name == "Trade":
                found.add("unknown")
            elif word.arg == "entry":
                value = word.value
                fixed = isinstance(value, ast.Constant) and isinstance(value.value, str)
                found.add(str(value.value) if isinstance(value, ast.Constant) and fixed
                          else "unknown")
    return found


def desk_ready(screened: dict[str, Any]) -> bool:
    """Can the paper desk place this idea's entries (rule 10)? ``entries`` joins those its code
    names and those it used in training and research. A screen from before funnel-2 holds none:
    only limit entries existed then. Paper (step 8, the owner's track; no code admits an idea there
    yet) may take only an idea for which this is true, until the desk can place the others."""
    return set(screened.get("entries", ["limit"])) <= set(DESK_ENTRIES)
