"""The funnel's decisions on a scored idea: first test, one fix, the screen, and the loss report.

Pure functions of ``Score``: no files, no ledger. Real ideas and the worthless ones of ``fakes`` go
through the same code. Each test and screen result also carries the reporting fields of ``shape``,
which decide nothing. All results are daily net R over the idea's markets together.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from math import ceil
from typing import Any

import numpy as np

from algua.funnel.attacks import DELAY, SHOWN, Attacks
from algua.funnel.engine import gross_r, net_r
from algua.funnel.fixes import block
from algua.funnel.score import TWO_R, Score, Scorer
from algua.funnel.shape import shape
from algua.markets.specs import SEALED, TRAIN_START, VALIDATION_START
from algua.scoring.score import BAR

Window = tuple[date, date]
EARLY: Window = (TRAIN_START, date(2019, 1, 1))
LATE: Window = (date(2019, 1, 1), VALIDATION_START)
TRAINING: Window = (TRAIN_START, VALIDATION_START)
RESEARCH: Window = (TRAIN_START, SEALED)
VALIDATION: Window = (VALIDATION_START, SEALED)  # the year after training: a gate before the exam

FIRST_T = 1.0  # step 4, before costs
DAYS_A_YEAR = 20
MIN_TRADES = 40
NEARBY_POSITIVE = 2 / 3
TREND_DAYS = 20
COIN_SHARE = 95  # percentile of the coin-flip runs the idea's net R must beat
MAX_COST_R = 0.1  # average cost per filled trade, in R


def t_stat(daily: np.ndarray) -> float:
    """t of the daily mean over every session; minus infinity where nothing varies."""
    sd = float(daily.std(ddof=1)) if len(daily) > 1 else 0.0
    return float(daily.mean()) / sd * len(daily) ** 0.5 if sd > 0 else float("-inf")


def inside(score: Score, window: Window) -> np.ndarray:
    return np.array([window[0] <= d < window[1] for d in score.days], dtype=bool)


def _active(score: Score, on: np.ndarray) -> bool:
    """At least ``DAYS_A_YEAR`` days with a filled trade per 252 sessions."""
    return int((score.trades[:, on].sum(axis=0) > 0).sum()) >= DAYS_A_YEAR * int(on.sum()) / 252


def first_test(score: Score) -> dict[str, Any]:
    """Step 4, early years only: worth more than nothing before costs, and than random timing."""
    on = inside(score, EARLY)
    gross, net = t_stat(score.gross.sum(axis=0)[on]), score.total()[on]
    checks = {"profit_before_costs": gross >= FIRST_T, "trades_enough": _active(score, on),
              "beats_random_timing": float(net.sum()) > float(score.control[:, on].sum())}
    return {"passed": all(checks.values()), "checks": checks, "gross_t": gross,
            "net_t": t_stat(net), "net_r": float(net.sum()),
            "trades": int(score.trades[:, on].sum()), **shape(score, on)}


@dataclass(frozen=True)
class FixResult:
    early: bool  # raises t after costs on the early years, and still trades enough
    late: bool  # the same on the late years
    early_t: float

    @property
    def kept(self) -> bool:
        return self.early and self.late


def judge_fix(before: Score, after: Score, link: bool = False) -> FixResult:
    """Step 5. The refiner may see ``early_t``; of the late years it learns yes or no only. For an
    idea from a link the late years stay shut until the screen."""
    helps = []
    for window in (EARLY, EARLY if link else LATE):
        on = inside(after, window)
        was, now = (t_stat(s.total()[on]) for s in (before, after))
        helps.append((now > was and _active(after, on), now))
    return FixResult(helps[0][0], helps[1][0], helps[0][1])


def nearby(params: dict[str, int]) -> list[dict[str, int]]:
    """Two thirds and three halves of each of the first four parameters, without the base."""
    out: list[dict[str, int]] = []
    for name in list(params)[:4]:
        out += [{**params, name: round(params[name] * a / b)} for a, b in ((2, 3), (3, 2))]
    return [p for p in out if p != params]


def screen(score: Score, around: Callable[[], Sequence[Score]], attacks: Attacks,
           regime: str | None = None, bar: float = BAR,
           link_bar: float | None = None) -> dict[str, Any]:
    """Step 6 on all training years after costs. ``around`` scores the nearby settings and
    ``attacks`` replays the idea's own trades with a coin for their side and decided later
    (``funnel.attacks``); both are only called for an idea that reaches the bar. An idea from a
    link was found in the early years, so it must also reach ``link_bar`` on the late ones alone.
    Every check can only fail an idea."""
    if not bar >= BAR:
        raise ValueError(f"the bar never goes below {BAR}")  # owner decision, 2026-12-15
    on = inside(score, TRAINING)
    by_market, daily = score.daily[:, on], score.total()[on]
    t, total, n = t_stat(daily), float(daily.sum()), len(daily)
    gross, filled = score.gross.sum(axis=0)[on], int(score.trades[:, on].sum())
    cost = float(gross.sum()) - total
    result: dict[str, Any] = {
        "t": t, "net_r": total, "trades": filled,
        "double_cost_t": t_stat(2 * daily - gross), "double_cost_r": total - cost,
        "cost_per_trade_r": cost / filled if filled else None,
        "without_best_days_r": without_best_days(daily), **shape(score, on)}
    if not t >= bar:
        return {"passed": False, "checks": {"t_at_bar": False}, **result}
    days = [d for d, x in zip(score.days, on, strict=True) if x]
    quarter = np.array([d.year * 4 + (d.month - 1) // 3 for d in days])
    quarters = np.bincount(quarter - quarter.min(), weights=daily)
    blocks = [float(daily[n * i // 4 : n * (i + 1) // 4].sum()) for i in range(4)]
    wild = score.wild[:, on]
    others = [float(s.total()[on].sum()) > 0 for s in around()]
    attacked = attacks(on)
    result["coin_flip_p95_r"] = float(np.percentile(attacked.coin, COIN_SHARE))
    result |= {f"late_{k}_r": attacked.late[k] for k in (DELAY, *SHOWN)}
    checks = {
        "t_at_bar": True,
        "trades_enough": result["trades"] >= MIN_TRADES,
        "nearby_settings_profit": not others or sum(others) >= NEARBY_POSITIVE * len(others),
        "beats_random_timing": total > float(score.control[:, on].sum()),
        "no_single_quarter": total > max(float(quarters.max()), 0.0),
        "three_of_four_blocks": sum(b > 0 for b in blocks) >= 3,
        "calm_profit": regime == "wild" or float(by_market[~wild].sum()) > 0,
        "wild_profit": regime == "calm" or float(by_market[wild].sum()) > 0,
        "profit_without_best_market": len(by_market) == 1
        or total > float(by_market.sum(axis=1).max()),
        # The owner's 2R rule as traded: average win at least twice the average loss, net of costs.
        "payoff_at_least_2r": result["per_trade"]["payoff"] is None
        or result["per_trade"]["payoff"] >= TWO_R,
        # Rule 7 and the Algovibes battery (2026-12-18): its side must matter, a minute's delay
        # must not erase it, and costs must stay small against the risk.
        "beats_coin_flip_direction": total > result["coin_flip_p95_r"],
        "late_entry_profit": result[f"late_{DELAY}_r"] > 0,
        "double_cost_profit": result["double_cost_r"] > 0,
        "cost_per_trade_under_0_1r": not filled or cost / filled <= MAX_COST_R,
    }
    if link_bar is not None:
        result["late_t"] = t_stat(score.total()[inside(score, LATE)])
        checks["link_holds_later"] = result["late_t"] >= link_bar
    return {"passed": all(checks.values()), "checks": checks, **result}


def without_best_days(daily: np.ndarray) -> float:
    """Total R without the best 5% of the days that traded. Shown, never a check."""
    active = np.sort(daily[daily != 0])[::-1]
    return float(daily.sum() - active[: ceil(len(active) * 0.05)].sum())


def losses(score: Score, scorer: Scorer) -> dict[str, dict[str, dict[str, float]]]:
    """Every filled trade of the early years, split four ways: where does the money go?"""
    row = {d: i for i, d in enumerate(scorer.panel.days)}
    split: dict[str, dict[str, list[tuple[float, float]]]] = {
        k: {} for k in ("hours", "day", "trend", "ended")}
    on = inside(score, EARLY)
    for col, trade, fill in score.fills:
        if not on[col] or fill.entry_minute is None:
            continue
        result = (net_r(trade, fill), gross_r(trade, fill))
        daily = scorer.daily[trade.market]
        n = int(np.searchsorted(daily.at, row[score.days[col]]))
        closes = daily.rows[max(0, n - TREND_DAYS - 1) : n]
        steps = np.diff(closes[:, 3])[np.diff(closes[:, 5]) == 0]  # a roll is not a move
        move = int(steps.sum()) * trade.side
        wild = score.wild[score.markets.index(trade.market), col]
        for name, part in (("hours", block(trade.index)), ("day", "wild" if wild else "calm"),
                           ("trend", "with" if move > 0 else "against" if move < 0 else "flat"),
                           ("ended", fill.outcome)):
            split[name].setdefault(part, []).append(result)
    return {name: {part: {"trades": len(r), "losing": sum(x < 0 for x, _ in r),
                          "net_r": round(sum(x for x, _ in r), 2),
                          "gross_r": round(sum(x for _, x in r), 2)}
                   for part, r in sorted(parts.items())} for name, parts in split.items()}
