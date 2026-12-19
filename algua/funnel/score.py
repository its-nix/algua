"""Score one rule on the panel: what a rule sees, and its daily result per market in R.

A rule is a pure function ``rule(day, params) -> list[Trade]``. ``Day`` hands it whole sessions, so
it could read past its own decision minute; ``score`` catches that by overwriting everything after
the decision and asking again (rule 1, no look-ahead). The check samples days on a fixed schedule:
it finds mistakes, not a rule written to hide from it, so an idea's code is also reviewed before
its exam. Sizes are the rule's own, normally shares of ``day.adr``. Every result is in R, the
trade's own planned stop, and a group's result is the sum over its markets, so each market carries
equal risk.
"""

import hashlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from functools import lru_cache
from types import MappingProxyType as Fixed

import numpy as np

from algua.funnel.dates import releases, sessions_left
from algua.funnel.engine import Fill, Trade, gross_r, net_r, replay
from algua.funnel.panel import FIELDS, MINUTES, Panel

ADR_DAYS = 20  # sessions averaged into ``Day.adr``
HISTORY = 250  # earlier sessions' daily rows a rule may read
PRIOR = 60  # earlier sessions' minute bars a rule may read
CHECK_EVERY, CHECK_FIRST = 50, 20  # look-ahead check: every 50th scored day, and the first trades
PEER_SEED = 20261215
# The owner's 2R rule (2026-12-17): every trade a rule returns aims at least twice its risk.
TWO_R = 2


class IdeaFault(ValueError):
    """The rule itself is at fault: it raised, or returned something that cannot be traded."""


class UnderTwoR(IdeaFault):
    """A trade whose target is under twice its stop: the owner's 2R rule (2026-12-17)."""


class LookAhead(IdeaFault):
    """The rule used data from after its own decision minute."""


@dataclass(frozen=True, eq=False)
class Daily:
    """One market's own sessions: which panel rows it trades on, and one row for each."""

    at: np.ndarray  # panel rows where the market is present
    rows: np.ndarray  # open, high, low, close, volume, contract (ticks)
    adr: np.ndarray  # mean range of the ADR_DAYS sessions before each row; nan without them
    wild: np.ndarray  # that mean is above the median range of the HISTORY sessions before


def summarize(panel: Panel, key: str) -> Daily:
    at = np.flatnonzero(panel.contract[key] > 0)
    rows = np.zeros((len(at), len(FIELDS) + 1), dtype=np.int64)
    for n, i in enumerate(at):
        bars = np.asarray(panel.bars[key][i])
        traded = bars[bars[:, 4] > 0]
        rows[n] = (traded[0, 0], traded[:, 1].max(), traded[:, 2].min(), traded[-1, 3],
                   traded[:, 4].sum(), panel.contract[key][i])
    rows.setflags(write=False)  # shared by every later day's ``history``
    ranges = rows[:, 1] - rows[:, 2]
    total = np.concatenate([[0.0], np.cumsum(ranges)])
    adr = np.full(len(at) + 1, np.nan)
    adr[ADR_DAYS:] = (total[ADR_DAYS:] - total[:-ADR_DAYS]) / ADR_DAYS
    wild = np.array([a > np.median(ranges[max(0, n - HISTORY) : n]) if a > 0 else False
                     for n, a in enumerate(adr)])
    return Daily(at, rows, adr, wild)


@dataclass(frozen=True, eq=False)
class Day:
    """What a rule sees on one session. ``bars[m][i]`` is minute ``i`` of market ``m``.

    The release dates and sessions left come from schedules published in advance, not from the
    panel. A desk that runs a rule must hand it the same fields (rule 10). Read ``bars`` only up to
    the decision minute. ``markets`` are the idea's own markets that trade
    today and can be sized; ``bars`` and ``adr`` hold every market of the panel that is present.
    """

    date: date
    markets: tuple[str, ...]
    bars: Mapping[str, np.ndarray]  # (MINUTES, 5): open, high, low, close in ticks, volume
    adr: Mapping[str, float]  # mean range of the 20 sessions before today, in ticks
    wild: Mapping[str, bool]  # ranges have lately been above the market's one-year median
    history: Mapping[str, np.ndarray]  # 250 earlier sessions: open, high, low, close, volume, id
    events: Mapping[str, int]  # today's scheduled releases and their minute (``funnel.dates``)
    month_end: int  # scheduled sessions left in the month after today: 0 on its last
    _prior: Callable[[str, int], np.ndarray | None]  # reaches earlier sessions only

    def prior(self, market: str, back: int = 1) -> np.ndarray | None:
        """The market's minute bars ``back`` sessions ago (1 to 60), or None without them."""
        if not 1 <= back <= PRIOR:
            raise ValueError(f"prior sessions reach back 1 to {PRIOR}")
        return self._prior(market, back)


Rule = Callable[[Day, dict[str, int]], list[Trade]]


@dataclass(frozen=True, eq=False)
class Score:
    """Per market (rows, in ``markets`` order) and scored session (columns)."""

    markets: tuple[str, ...]
    days: tuple[date, ...]
    daily: np.ndarray  # net R
    gross: np.ndarray  # R before costs
    control: np.ndarray  # net R of the same trades on another session: matched random entries
    trades: np.ndarray  # filled trades
    wild: np.ndarray  # the market's day counted as wild
    fills: tuple[tuple[int, Trade, Fill], ...]  # (column of ``days``, trade, what happened)

    def total(self) -> np.ndarray:
        """The idea's daily result: equal risk in every market."""
        return self.daily.sum(axis=0)


class Scorer:
    """A panel with its daily summaries, reused across rules."""

    def __init__(self, panel: Panel) -> None:
        self.panel = panel
        self.daily = {k: summarize(panel, k) for k in panel.bars}
        # The variants of one idea share most of their days and trades.
        self.day = lru_cache(5_000)(self._day)
        self.replay = lru_cache(300_000)(self._replay)

    def _replay(self, i: int, trade: Trade) -> Fill:
        return replay(self.panel.bars[trade.market][i], trade)

    def _day(self, i: int, markets: tuple[str, ...]) -> Day:
        bars, adr, wild, history, before = {}, {}, {}, {}, {}
        for key, d in self.daily.items():
            n = int(np.searchsorted(d.at, i))
            before[key] = d.at[:n]
            history[key] = d.rows[max(0, n - HISTORY) : n]
            if n < len(d.at) and d.at[n] == i:
                bars[key] = self.panel.bars[key][i]
                if d.adr[n] > 0:  # False for nan too
                    adr[key] = float(d.adr[n])
                    wild[key] = bool(d.wild[n])
        live = tuple(m for m in markets if m in adr)

        def prior(market: str, back: int) -> np.ndarray | None:
            rows = before[market]
            return self.panel.bars[market][rows[-back]] if len(rows) >= back else None

        today = self.panel.days[i]
        return Day(today, live, Fixed(bars), Fixed(adr), Fixed(wild), Fixed(history),
                   releases(today), sessions_left(today), prior)

    def score(self, rule: Rule, params: dict[str, int], markets: Sequence[str], first: date,
              last: date, restate: bool = True, two_r: bool = True) -> Score:
        """Every session in ``[first, last)``. Exam scoring passes ``restate=False``. Only the EDA
        pages, which decide nothing, pass ``two_r=False`` to replay ideas older than the 2R rule.

        A trade on a market that is absent today, or decided in a minute without a trade, is not
        taken, in research and in the exam alike. A market outside ``markets`` is an error.
        """
        markets = tuple(markets)
        rows = [i for i, d in enumerate(self.panel.days) if first <= d < last]
        shape = (len(markets), len(rows))
        daily, gross, control = np.zeros(shape), np.zeros(shape), np.zeros(shape)
        trades, wild = np.zeros(shape, dtype=int), np.zeros(shape, dtype=bool)
        where = {m: k for k, m in enumerate(markets)}
        peers = {m: self._peers(m, rows) for m in markets}
        fills: list[tuple[int, Trade, Fill]] = []
        checked = 0
        for col, i in enumerate(rows):
            day = self.day(i, markets)
            if not day.markets:
                continue
            for m in day.markets:
                wild[where[m], col] = day.wild[m]
            found = _ask(rule, day, params, two_r)
            if found and (checked < CHECK_FIRST or col % CHECK_EVERY == 0):
                checked += 1
                _check(rule, params, day, found, i, two_r)
            free = dict.fromkeys(markets, 0)
            for trade in sorted(found, key=lambda t: t.index):
                m = trade.market
                if m not in where:
                    raise IdeaFault(f"traded {m}, which is not one of the idea's markets")
                if m not in day.markets or not day.bars[m][trade.index, 4]:
                    continue
                if trade.index + 1 < free[m]:
                    continue  # one position per market at a time
                fill = self.replay(i, trade)
                free[m] = fill.over
                fills.append((col, trade, fill))
                daily[where[m], col] += net_r(trade, fill, restate)
                gross[where[m], col] += gross_r(trade, fill)
                trades[where[m], col] += fill.entry_minute is not None
                control[where[m], col] += self._random(trade, day.adr[m], *peers[m][i], restate)
        return Score(markets, tuple(self.panel.days[i] for i in rows), daily, gross, control,
                     trades, wild, tuple(fills))

    def _peers(self, market: str, rows: list[int]) -> dict[int, tuple[int, float]]:
        """Each scored session's partner: the next one in a fixed shuffle, and its ADR."""
        d = self.daily[market]
        at = {int(i): float(a) for i, a in zip(d.at, d.adr[:-1], strict=True) if a > 0}
        here = sorted((i for i in rows if i in at), key=lambda i: hashlib.sha256(
            f"{PEER_SEED} {self.panel.days[i]}".encode()).digest())
        return {i: (j, at[j]) for i, j in zip(here, here[1:] + here[:1], strict=True)}

    def _random(self, trade: Trade, adr: float, peer: int, peer_adr: float, restate: bool
                ) -> float:
        """The trade's clock minute, side, entry and sizes (rescaled) on the partner session."""
        bars = self.panel.bars[trade.market][peer]
        if not bars[trade.index, 4]:
            return 0.0

        def resize(ticks: int) -> int:
            return max(round(ticks * peer_adr / adr), 1)

        there = replace(
            trade, stop=resize(trade.stop), target=resize(trade.target),
            trail=None if trade.trail is None else resize(trade.trail),
            breakeven=None if trade.breakeven is None else resize(trade.breakeven),
            offset=None if trade.offset is None else resize(trade.offset))
        return net_r(there, self.replay(peer, there), restate)


def _ask(rule: Rule, day: Day, params: dict[str, int], two_r: bool = True) -> list[Trade]:
    try:
        found = rule(day, dict(params))
    except MemoryError:  # the machine's fault, not the idea's
        raise
    except (Exception, SystemExit) as exc:
        # Its own words could quote prices, and this text reaches models and the owner's sheet.
        kind = type(exc).__name__ if type(exc).__module__ == "builtins" else "an error of its own"
        raise IdeaFault(f"{day.date}: {kind}") from exc
    if not isinstance(found, list) or not all(isinstance(t, Trade) for t in found):
        raise IdeaFault(f"{day.date}: a rule returns a list of Trade")
    for trade in found:  # sizes stay out of the words: they come from the day's range
        if two_r and trade.target < TWO_R * trade.stop:
            raise UnderTwoR(f"{day.date}: a {trade.market} trade's target is under twice its stop; "
                            "every trade must aim at least 2R (target >= 2 x stop)")
    return found


def _check(rule: Rule, params: dict[str, int], day: Day, found: list[Trade], seed: int,
           two_r: bool = True) -> None:
    """Every trade must come back when all that follows its decision minute is invented."""
    for trade in found:
        rng = np.random.default_rng([seed, trade.index])
        bars = {}
        for key, real in day.bars.items():
            fake = np.array(real)
            n = MINUTES - trade.index - 1
            step = max(round(day.adr.get(key, 100.0) / 10), 1)
            path = np.maximum(fake[trade.index, 3] + rng.integers(-step, step + 1, n).cumsum(), 1)
            fake[trade.index + 1 :] = np.stack(
                [path, path + step, np.maximum(path - step, 1), path, rng.integers(1, 1000, n)],
                axis=1)
            bars[key] = fake
        if trade not in _ask(rule, replace(day, bars=Fixed(bars)), params, two_r):
            raise LookAhead(f"{day.date}: the {trade.market} trade at minute {trade.index} changes "
                            "with data from after its decision")
