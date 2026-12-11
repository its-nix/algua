"""Equal-risk units and research screen v3 (spec 2026-12-10-volatility-sized-measurement).

Distances are shares of ADR, the mean cash-session range of the prior ``ADR_DAYS`` sessions, and
every result is in R: net dollars over the dollars lost at the trade's own planned stop, with costs
restated at one index level. The screen
keeps the best of at most nine settings and judges the whole procedure, so calibration and real
ideas call the same ``judge``. Pure arithmetic: no data access.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from math import ceil

import numpy as np

from algua.futures.market import MES_TICK_SIZE
from algua.futures.simulator import STOP_SLIPPAGE_TICKS, TIMED_EXIT_SLIPPAGE_TICKS, Episode

SCREEN = "v3"
# T*: the kept setting's minimum train t. Changes only by a new preregistered calibration
# (docs/research/2026-12-10-screen-v3-preregistration.md).
T_MIN = 2.70
ADR_DAYS = 20
# The range the worker brief quoted when the fixed-tick ideas were written ("about 160 ticks").
LEGACY_ADR = 160
MIN_STOP = 8  # ticks; a tighter stop is mostly costs
TICK_USD = float(MES_TICK_SIZE) * 5  # MES multiplier $5 per index point
# Costs are fixed per contract, so they took a larger share of each trade when the index was low.
# The level is the mean close of the last 20 research sessions, to 100 points (amendment 1).
COST_LEVEL = 5900 / float(MES_TICK_SIZE)  # ticks
SLIPPAGE = {"stop": STOP_SLIPPAGE_TICKS, "time_exit": TIMED_EXIT_SLIPPAGE_TICKS,
            "force_flat": TIMED_EXIT_SLIPPAGE_TICKS}  # ticks, by episode outcome
MIN_TRADES = 40  # a setting with fewer train trades cannot be kept
STEPS = ((2, 3), (3, 2))
MAX_TUNED = 4
OTHERS_POSITIVE = 2 / 3


def adr(ranges: Sequence[int]) -> float | None:
    """Mean range of the last ``ADR_DAYS`` sessions in ticks; None without that much history."""
    recent = ranges[-ADR_DAYS:]
    return sum(recent) / ADR_DAYS if len(recent) == ADR_DAYS else None


def from_legacy(ticks: int, adr_ticks: float, floor: int = MIN_STOP) -> int:
    """A distance written for a ``LEGACY_ADR`` day, resized to today's ADR."""
    return max(round(ticks * adr_ticks / LEGACY_ADR), floor)


def net_r(episode: Episode, stop: int, restate: bool = True) -> float:
    """Net result in R of the planned ``stop``, with research costs as at ``COST_LEVEL``.

    Fees and exit slippage shrink by entry price over ``COST_LEVEL`` and never grow. The sealed exam
    passes ``restate=False`` and keeps actual costs.
    """
    if episode.entry is None:
        return 0.0
    costs = float(episode.fees) + SLIPPAGE.get(episode.outcome, 0) * TICK_USD
    waived = costs * (1 - min(episode.entry.ticks / COST_LEVEL, 1.0)) if restate else 0.0
    return (float(episode.net_dollars) + waived) / (stop * TICK_USD)


def settings(params: dict[str, int]) -> list[dict[str, int]]:
    """The base, then 2/3 and 3/2 of each of the first four parameters: at most nine."""
    out = [dict(params)]
    for name in list(params)[:MAX_TUNED]:
        out += [{**params, name: round(params[name] * a / b)} for a, b in STEPS]
    return out


def t_stats(daily: np.ndarray) -> np.ndarray:
    """t of the mean along the last axis; minus infinity where nothing varies."""
    sd = daily.std(axis=-1, ddof=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = daily.mean(axis=-1) / sd * np.sqrt(daily.shape[-1])
    return np.where(sd > 0, t, -np.inf)


@dataclass(frozen=True)
class Calendar:
    """Train sessions in date order: calendar quarter index and the more volatile half by ADR."""

    quarter: np.ndarray
    volatile: np.ndarray

    @classmethod
    def of(cls, days: Sequence[date], adrs: Sequence[float]) -> "Calendar":
        ids = np.array([d.year * 4 + (d.month - 1) // 3 for d in days])
        values = np.asarray(adrs, dtype=float)
        return cls(ids - ids.min(), values > np.median(values))


def judge(daily: np.ndarray, control: np.ndarray, trades: np.ndarray, calendar: Calendar,
          regime: str | None = None) -> tuple[int | None, float, dict[str, bool]]:
    """Keep the best setting and apply every v3 check except the t bar.

    ``daily`` is settings x train sessions in R, ``control`` each setting's total R on matched
    random entries and ``trades`` its filled trades. A setting that failed to run is all zeros.
    ``regime`` ("calm" or "volatile") is declared before scoring and waives only the other half.
    """
    t = np.where(trades >= MIN_TRADES, t_stats(daily), -np.inf)
    best = int(np.argmax(t))
    if not np.isfinite(t[best]):
        return None, float("-inf"), {"active": False}
    totals = daily.sum(axis=1)
    mine, total = daily[best], float(totals[best])
    others = np.delete(totals, best)
    quarters = np.bincount(calendar.quarter, weights=mine)
    n = len(mine)
    blocks = [mine[n * i // 4 : n * (i + 1) // 4].sum() for i in range(4)]
    calm, volatile = mine[~calendar.volatile].sum(), mine[calendar.volatile].sum()
    checks = {
        "active": True,
        "others_positive": len(others) == 0 or float((others > 0).mean()) >= OTHERS_POSITIVE,
        "beats_random_control": total > control[best],
        "no_single_quarter": total > max(float(quarters.max()), 0.0),
        "three_of_four_blocks": sum(b > 0 for b in blocks) >= 3,
        "calm_and_volatile": (regime == "volatile" or calm > 0)
        and (regime == "calm" or volatile > 0),
    }
    return best, float(t[best]), {k: bool(v) for k, v in checks.items()}  # plain bools: stored


def without_best_days(daily: np.ndarray) -> float:
    """Total R without the best ceil(5%) of active sessions. A warning, never a check."""
    active = np.sort(daily[daily != 0])[::-1]
    return float(daily.sum() - active[: ceil(len(active) * 0.05)].sum())


EXAM_T = 3.0


def exam(research: tuple[int, float, float], sealed: np.ndarray) -> dict[str, float | bool]:
    """The final exam: positive sealed R, and t >= 3 over research and sealed sessions together.

    ``research`` is (sessions, sum, sum of squares) of the kept setting's daily R.
    """
    n, total, squares = research
    n, total = n + len(sealed), total + float(sealed.sum())
    squares += float((sealed**2).sum())
    variance = (squares - total**2 / n) / (n - 1)
    t = total / n / (variance / n) ** 0.5 if variance > 0 else float("-inf")
    return {"sealed_positive": bool(sealed.sum() > 0), "combined_t": t,
            "passed": bool(sealed.sum() > 0 and t >= EXAM_T)}
