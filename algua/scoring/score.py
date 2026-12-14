"""Score a daily return series: the same statistics and honesty checks for every study.

A study hands over one row per trading session in the window: the gross return, the cost (both
as fractions of the traded notional) and whether a position was held. Flat days are zero, so
``t`` is mean / SD x sqrt(n) over every session, the form the exam uses.

Honesty checks reported for every result (AGENTS.md rule 7):

- costs are on: ``t`` is net; ``gross_t`` is shown beside it, never instead of it;
- ``double_cost_t``: the same days with twice the costs;
- ``best_days_removed_t``: net t after deleting the best ``BEST_DAYS`` sessions;
- ``t_before_2017`` / ``t_from_2017``: the two halves;
- the random-direction control: ``coin_share`` of runs with random sides reaching the real t.

A statistic that cannot be computed (fewer than two sessions, no variance, a half with no days)
is ``None``, never a 0.0 that reads like a measurement. Pure arithmetic: no data access, no
ledger writes.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from math import sqrt
from typing import Any

import numpy as np

from algua.markets.specs import RESEARCH, Window

HALF = date(2017, 1, 1)
BEST_DAYS = 10
BAR, NEAR = 2.70, 1.5  # screen bar on train t, and the near-miss band


def t_stat(x: Sequence[float] | np.ndarray) -> float | None:
    a = np.asarray(x, float)
    sd = a.std(ddof=1) if len(a) > 1 else 0.0
    # A near-constant series (sd at float noise) has no defined t either.
    return round(float(a.mean() / sd * sqrt(len(a))), 3) if sd > 1e-15 else None


def bp(x: np.ndarray) -> float | None:
    return round(float(np.mean(x)) * 1e4, 2) if len(x) else None


@dataclass(frozen=True, eq=False)
class Daily:
    """One row per session: gross return, cost and whether a position was held."""

    days: tuple[date, ...]
    gross: np.ndarray
    cost: np.ndarray
    active: np.ndarray

    def __post_init__(self) -> None:
        if not len(self.days) == len(self.gross) == len(self.cost) == len(self.active):
            raise ValueError("days, gross, cost and active must have one row per session")
        if any(a >= b for a, b in zip(self.days, self.days[1:], strict=False)):
            raise ValueError("days must be strictly increasing")

    @classmethod
    def of(cls, days, gross, cost, active) -> "Daily":
        return cls(tuple(days), np.asarray(gross, float), np.asarray(cost, float),
                   np.asarray(active, bool))

    @property
    def net(self) -> np.ndarray:
        return self.gross - self.cost

    def between(self, start: date, end: date) -> "Daily":
        keep = np.asarray([start <= d < end for d in self.days], bool)
        return Daily(tuple(d for d, k in zip(self.days, keep, strict=True) if k),
                     self.gross[keep], self.cost[keep], self.active[keep])


def summary(d: Daily) -> dict[str, Any]:
    net, early = d.net, np.asarray([day < HALF for day in d.days], bool)
    best = np.sort(net)[:-BEST_DAYS] if len(net) > BEST_DAYS + 1 else net[:0]
    years: dict[str, float] = {}
    for day, value in zip(d.days, net, strict=True):
        years[str(day.year)] = years.get(str(day.year), 0.0) + float(value)
    return {
        "sessions": len(d.days), "active_days": int(d.active.sum()),
        "t": t_stat(net), "gross_t": t_stat(d.gross),
        "double_cost_t": t_stat(d.gross - 2 * d.cost),
        "best_days_removed_t": t_stat(best),
        "active_t": t_stat(net[d.active]), "gross_active_t": t_stat(d.gross[d.active]),
        "net_bp_per_active_day": bp(net[d.active]),
        "gross_bp_per_active_day": bp(d.gross[d.active]),
        "cost_bp_per_active_day": bp(d.cost[d.active]),
        "net_return": round(float(net.sum()), 4),
        "t_before_2017": t_stat(net[early]), "t_from_2017": t_stat(net[~early]),
        "return_by_year": {y: round(v, 4) for y, v in years.items()},
    }


def score(d: Daily, window: Window = RESEARCH) -> dict[str, dict[str, Any]]:
    """Train and validation summaries (sessions outside both windows are ignored)."""
    return {"train": summary(d.between(window.train_start, window.validation_start)),
            "validation": summary(d.between(window.validation_start, window.sealed))}


def coin_share(real_train_t: float | None, coin_train_ts: Sequence[float | None]) -> float | None:
    """Share of random-direction runs whose train t reached the real one (undefined: not)."""
    if not coin_train_ts or real_train_t is None:
        return None
    reached = sum(t is not None and t >= real_train_t for t in coin_train_ts)
    return round(reached / len(coin_train_ts), 3)


def verdict(train_t: float | None, validation_return: float) -> str:
    """The 2026-12-13 decision rule: clear the bar on train and make money in validation."""
    if train_t is None or validation_return <= 0:
        return "fail"
    return "clears_screen" if train_t >= BAR else "near_miss" if train_t >= NEAR else "fail"
