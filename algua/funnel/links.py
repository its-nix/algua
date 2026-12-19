"""Unexpected links: does something known now go with what another market does next?

Protocol: ``docs/research/2026-12-16-funnel-links-preregistration.md``. Only 2010 to 2018 is
compared. A link is a lead for a writer, never evidence: an idea built on one must prove itself on
2019 to 2023, once, at the screen.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Any

import numpy as np

from algua.funnel.panel import MINUTES, index
from algua.funnel.score import ADR_DAYS, Scorer
from algua.funnel.steps import EARLY
from algua.markets.specs import CALIBRATED

MOMENTS = {"20:00": index(20), "02:00": index(2), "08:30": index(8, 30), "10:30": index(10, 30),
           "12:30": index(12, 30)}
AHEAD = {"hour": 60, "three hours": 180, "until 14:55": MINUTES}
CLOSE = index(14, 55)
FRESH = 10  # a market without a trade in so many minutes is not compared
CUT, CUT_RATIO = 3.0, 5.0
WEEK = 5
MONTH_EDGE = 3
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
SHOWN, PER_PAIR = 40, 3
LEAST = 250  # sessions with both values


@dataclass(frozen=True, eq=False)
class Fact:
    name: str
    about: tuple[str, ...]  # its markets; none for the calendar
    ratio: bool  # compared with its own median instead of zero


@dataclass(frozen=True, eq=False)
class Measured:
    facts: tuple[Fact, ...]
    known: np.ndarray  # facts x moments x sessions, nan where unknown
    after: np.ndarray  # markets x horizons x moments x sessions, shares of the average range
    early: np.ndarray  # sessions of 2010 to 2018


@dataclass(frozen=True)
class Link:
    fact: int
    market: str
    moment: int
    ahead: int
    t: float


def measure(scorer: Scorer) -> Measured:
    panel = scorer.panel
    moments, n = list(MOMENTS.values()), len(panel.days)
    blank = (len(moments), n)
    facts: list[Fact] = []
    known: list[np.ndarray] = []
    after = np.full((len(CALIBRATED), len(AHEAD), *blank), np.nan)
    moved: dict[str, np.ndarray] = {}

    def keep(name: str, about: tuple[str, ...], values: np.ndarray, ratio: bool = False) -> None:
        facts.append(Fact(name, about, ratio))
        known.append(np.clip(values, -CUT, CUT_RATIO if ratio else CUT))

    for k, (m, daily) in enumerate((m, scorer.daily[m]) for m in CALIBRATED):
        since, hour, volume, width = (np.full(blank, np.nan) for _ in range(4))
        for own, row in enumerate(daily.at):
            bars = np.asarray(panel.bars[m][row])
            traded, adr = bars[:, 4] > 0, daily.adr[own]
            for at, i in enumerate(moments):
                if not traded[: i + 1].any() or not adr > 0:
                    continue
                seen, now = bars[: i + 1][traded[: i + 1]], bars[i, 3]
                since[at, row] = (now - seen[0, 0]) / adr
                volume[at, row], width[at, row] = seen[:, 4].sum(), seen[:, 1].max() - seen[
                    :, 2].min()
                if traded[: i - 59].any():
                    hour[at, row] = (now - bars[i - 60, 3]) / adr
                if traded[i + 1 - FRESH : i + 1].any():
                    for h, minutes in enumerate(AHEAD.values()):
                        after[k, h, at, row] = (bars[min(i + minutes, CLOSE), 3] - now) / adr
        own_moves = (daily.rows[:, 3] - daily.rows[:, 0]).astype(float)
        last, week = np.full(n, np.nan), np.full(n, np.nan)
        for own, row in enumerate(daily.at):
            if daily.adr[own] > 0:  # so at least 20 sessions came before
                last[row] = own_moves[own - 1] / daily.adr[own]
                week[row] = own_moves[own - WEEK : own].sum() / daily.adr[own]
        moved[m] = since
        keep(f"{m}: move since the session opened", (m,), since)
        keep(f"{m}: move in the last hour", (m,), hour)
        keep(f"{m}: the last session's move", (m,), np.tile(last, (len(moments), 1)))
        keep(f"{m}: the last five sessions' moves", (m,), np.tile(week, (len(moments), 1)))
        keep(f"{m}: volume so far, against its usual", (m,), _usual(volume, daily.at), True)
        keep(f"{m}: range so far, against its usual", (m,), _usual(width, daily.at), True)
    for a, b in combinations(CALIBRATED, 2):
        keep(f"{a} minus {b}: moves since the session opened", (a, b), moved[a] - moved[b])
    for name, on in _calendar(panel.days).items():
        keep(name, (), np.tile(on.astype(float), (len(moments), 1)))
    early = np.array([EARLY[0] <= d < EARLY[1] for d in panel.days])
    return Measured(tuple(facts), np.stack(known), after, early)


def _usual(values: np.ndarray, at: np.ndarray) -> np.ndarray:
    """Each value over the mean of the market's 20 sessions before."""
    out = np.full_like(values, np.nan)
    for own in range(ADR_DAYS, len(at)):
        past = values[:, at[own - ADR_DAYS : own]]
        seen = (~np.isnan(past)).sum(axis=1)
        mean = np.nansum(past, axis=1) / np.maximum(seen, 1)
        out[:, at[own]] = np.divide(values[:, at[own]], mean, where=mean > 0,
                                    out=np.full(len(mean), np.nan))
    return out


def _calendar(days: Sequence[Any]) -> dict[str, np.ndarray]:
    """Known in advance. Sessions are counted from the panel: a month's edge is its own."""
    out = {f"it is {w}": np.array([d.weekday() == k for d in days])
           for k, w in enumerate(WEEKDAYS)}
    months = [(d.year, d.month) for d in days]
    place = np.array([months[:i].count(m) for i, m in enumerate(months)])
    size = np.array([months.count(m) for m in months])
    out["the first three sessions of a month"] = place < MONTH_EDGE
    out["the last three sessions of a month"] = place >= size - MONTH_EDGE
    return out


def strengths(got: Measured, shift: int = 0) -> np.ndarray:
    """t of every link, facts x markets x horizons x moments; nan where it is not compared.

    ``shift`` moves the facts by that many sessions: each keeps its habits and loses its ties.
    """
    known = np.roll(got.known, shift, axis=2)[:, :, got.early]
    after = np.clip(got.after[..., got.early], -CUT, CUT)
    out = np.full((known.shape[0], *after.shape[:3]), np.nan)
    for at in range(known.shape[1]):
        x, y = known[:, at], after[:, :, at].reshape(-1, after.shape[-1])
        on_x, on_y = (~np.isnan(v) for v in (x, y))
        x, y = np.nan_to_num(x), np.nan_to_num(y)
        fx, fy = on_x.astype(float), on_y.astype(float)
        n = np.maximum(fx @ fy.T, 1)
        mean_x, mean_y = x @ fy.T / n, fx @ y.T / n
        var_x, var_y = (x**2) @ fy.T / n - mean_x**2, fx @ (y**2).T / n - mean_y**2
        bad = (n < LEAST) | (var_x < 1e-12) | (var_y < 1e-12)
        r = (x @ y.T / n - mean_x * mean_y) / np.sqrt(np.where(bad, 1.0, var_x * var_y))
        t = np.where(bad, np.nan, r * np.sqrt((n - 2) / np.maximum(1 - r**2, 1e-12)))
        out[..., at] = t.reshape(len(known), *after.shape[:2])
    for f, fact in enumerate(got.facts):
        for k, m in enumerate(CALIBRATED):
            if m in fact.about:
                out[f, k] = np.nan
    return out


def strongest(t: np.ndarray) -> list[Link]:
    """The links a writer may see: the best horizon of each, the strongest first."""
    size = np.nan_to_num(np.abs(t), nan=-1.0)
    ahead = size.argmax(axis=2)
    best = np.take_along_axis(size, ahead[:, :, None], axis=2)[:, :, 0]
    out: list[Link] = []
    seen: dict[tuple[int, int], int] = {}
    for flat in np.argsort(-best, axis=None, kind="stable"):
        f, k, at = (int(x) for x in np.unravel_index(flat, best.shape))
        if len(out) == SHOWN or best[f, k, at] <= 0:
            break
        if seen.get((f, k), 0) < PER_PAIR:
            seen[f, k] = seen.get((f, k), 0) + 1
            h = int(ahead[f, k, at])
            out.append(Link(f, list(CALIBRATED)[k], at, h, float(t[f, k, h, at])))
    return out


def shifts(got: Measured, scrambles: int, seed: int) -> list[int]:
    """Random moves of at least 60 sessions either way round."""
    n = got.known.shape[2]
    return [int(x) for x in np.random.default_rng([seed, 77]).integers(60, n - 60, scrambles)]


def size(got: Measured, link: Link, share: float = 0.1) -> float:
    """The average move the link's way on its strongest ``share`` of early days, before costs, as
    percent of the average range. Shown to writers, never used to choose."""
    x, usual = got.known[link.fact, link.moment][got.early], 0.0
    y = got.after[list(CALIBRATED).index(link.market), link.ahead, link.moment][got.early]
    if got.facts[link.fact].ratio:
        usual = float(np.nanmedian(x))
    both = ~np.isnan(x) & ~np.isnan(y) & (x != usual)
    x, y = x[both] - usual, y[both]
    strong = np.abs(x) >= np.quantile(np.abs(x), 1 - share)
    return 100 * float((np.sign(x) * np.sign(link.t) * y)[strong].mean())


def describe(got: Measured, link: Link) -> str:
    fact = got.facts[link.fact]
    high = "high" if fact.ratio else "up" if fact.about else "so"
    return (f"At {list(MOMENTS)[link.moment]}, when this is {high}: \"{fact.name}\", {link.market} "
            f"then tends to go {'up' if link.t > 0 else 'down'} over the next "
            f"{list(AHEAD)[link.ahead]}".replace("the next until", "the time until")
            + f" (strength {abs(link.t):.1f}; on its strongest tenth of days the move averaged "
            f"{size(got, link):.1f}% of the average range).")


def search(got: Measured, scrambles: int, seed: int) -> dict[str, Any]:
    """The real search next to what luck gives in the same one."""
    real = strengths(got)
    levels = (3.0, 3.5, 4.0, 4.5, 5.0)

    def above(t: np.ndarray) -> list[float]:
        best = np.nan_to_num(np.abs(t), nan=0.0).max(axis=2)
        return [float((best >= x).sum()) for x in levels] + [round(float(best.max()), 2)]

    luck = np.array([above(strengths(got, s)) for s in shifts(got, scrambles, seed)])
    found = strongest(real)
    return {"compared": int((~np.isnan(real)).sum()), "levels": levels,
            "links_at_level": above(real)[:-1], "strongest": above(real)[-1],
            "by_luck_at_level": [round(float(x), 1) for x in luck[:, :-1].mean(axis=0)],
            "by_luck_strongest": [round(float(x), 2) for x in np.percentile(luck[:, -1],
                                                                           (5, 50, 95))],
            "links": [{"text": describe(got, x), "fact": got.facts[x.fact].name,
                       "market": x.market, "moment": list(MOMENTS)[x.moment],
                       "ahead": list(AHEAD)[x.ahead], "t": round(x.t, 2)} for x in found]}
