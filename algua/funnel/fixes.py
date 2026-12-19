"""The fixed menu of fixes a losing-trade study may choose from (spec step 5).

A fix is a name, never code, so worthless ideas can be put through the very same choices
(``fakes``) and a refined idea is its own source plus a list of names. Four kinds: trade less, one
kind of day, another exit, a stronger signal.
"""

from collections.abc import Callable, Sequence
from dataclasses import replace
from functools import partial

from algua.funnel.engine import Trade
from algua.funnel.panel import MINUTES, index
from algua.funnel.score import TWO_R, Day, Rule

# Parts of the session by decision minute, Chicago time; the last entry is at 14:43.
BLOCKS = {"night": (0, index(7)), "open": (index(7), index(10)),
          "midday": (index(10), index(12, 30)), "afternoon": (index(12, 30), MINUTES)}

Change = Callable[[Trade, Day], Trade | None]


def block(minute: int) -> str:
    return next(name for name, (first, last) in BLOCKS.items() if first <= minute < last)


def _hours(name: str, inside: bool, trade: Trade, day: Day) -> Trade | None:
    return trade if (block(trade.index) == name) == inside else None


def _days(wild: bool, trade: Trade, day: Day) -> Trade | None:
    # A market absent today has no entry; the scorer would not take its trade either.
    return trade if day.wild.get(trade.market) == wild else None


def _resize(field: str, up: int, down: int, trade: Trade, day: Day) -> Trade:
    """A fix never breaks the 2R rule: a wider stop or a nearer target stops at 2R."""
    size = max(getattr(trade, field) * up // down, 1)
    if field == "stop":
        size = max(min(size, trade.target // TWO_R), 1)
    elif field == "target":
        size = max(size, TWO_R * trade.stop)
    return replace(trade, **{field: size})


def _leave(after: int, trade: Trade, day: Day) -> Trade:
    last = trade.index + after
    if trade.exit_index is not None:
        last = min(last, trade.exit_index)
    return replace(trade, exit_index=last) if last < MINUTES else trade


MENU: dict[str, Change] = {
    **{f"only_{b}": partial(_hours, b, True) for b in BLOCKS},
    **{f"not_{b}": partial(_hours, b, False) for b in BLOCKS},
    "only_calm": partial(_days, False), "only_wild": partial(_days, True),
    "stop_tighter": partial(_resize, "stop", 2, 3), "stop_wider": partial(_resize, "stop", 3, 2),
    "target_nearer": partial(_resize, "target", 2, 3),
    "target_farther": partial(_resize, "target", 3, 2),
    "leave_after_1h": partial(_leave, 60), "leave_after_3h": partial(_leave, 180),
}
FIRST = "first_trade_only"  # one entry per market and day
SIGNALS = {"signal_stronger": (5, 4), "signal_much_stronger": (3, 2)}
NAMES = (*MENU, FIRST, *SIGNALS)


def stronger(params: dict[str, int], signal: tuple[str, int], fixes: Sequence[str]
             ) -> dict[str, int]:
    """``params`` with the signal's threshold moved the stronger way by each signal fix."""
    name, way = signal
    out = dict(params)
    for fix in fixes:
        if fix in SIGNALS:
            up, down = SIGNALS[fix] if way > 0 else SIGNALS[fix][::-1]
            out[name] = round(out[name] * up / down)
    return out


def refine(rule: Rule, fixes: Sequence[str], signal: tuple[str, int] | None = None,
           two_r: bool = True) -> Rule:
    """``rule`` with ``fixes`` applied in order. ``two_r=False`` only for the EDA pages."""
    unknown = [f for f in fixes if f not in NAMES]
    if unknown or (signal is None and any(f in SIGNALS for f in fixes)):
        raise ValueError(f"fixes must come from the menu and fit the idea: {list(fixes)}")

    def refined(day: Day, params: dict[str, int]) -> list[Trade]:
        found = rule(day, stronger(params, signal, fixes) if signal else params)
        if not isinstance(found, list) or two_r and any(
                isinstance(t, Trade) and t.target < TWO_R * t.stop for t in found):
            return found  # unfixed, so the scorer judges the rule's own trades (2R rule)
        for fix in fixes:
            if fix in MENU:
                found = [t for trade in found if (t := MENU[fix](trade, day)) is not None]
            elif fix == FIRST:
                seen: dict[str, Trade] = {}
                for trade in sorted(found, key=lambda t: t.index):
                    seen.setdefault(trade.market, trade)
                found = list(seen.values())
        return found

    return refined if fixes else rule
