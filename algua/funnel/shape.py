"""How an idea's trades and days are shaped: shown beside each test and screen.

Reporting fields (owner approval, 2026-12-18; ``docs/research/2026-12-18-funnel-audit.md``, defect
3 and "Also confirmed"); only the payoff decides a verdict, in the screen. All R is net of costs,
per filled trade unless it says day.

- ``detectable_r``: the smallest true R per trade the screen's bar could see at these trades,
  ``BAR`` x the SD of R per trade / sqrt(trades). An idea whose own claim is smaller would likely
  fail even if it were right. The screen's t is on daily R; with one trade a day it is close to
  this per-trade form.
- ``win_rate``, ``avg_win_r``, ``avg_loss_r`` (a positive size), ``payoff`` (average win over
  average loss), and ``under_2r`` when the payoff is under 2: the owner's 2R rule (2026-12-17).
  The screen fails an idea on it (``steps.screen``, check ``payoff_at_least_2r``). A trade of
  exactly 0 R counts in neither; without a loss there is no payoff, and the flag is off.
- ``worst_day_r``, ``max_drawdown_r`` (the deepest fall of the summed daily R from its high), and
  ``longest_losing_streak`` (losing trades in a row, in the order they were decided).
"""

from typing import Any

import numpy as np

from algua.funnel.engine import net_r
from algua.funnel.score import TWO_R, Score
from algua.scoring.score import BAR


def shape(score: Score, on: np.ndarray) -> dict[str, Any]:
    """The fields for the sessions where ``on`` is True."""
    r = np.array([net_r(t, f) for col, t, f in score.fills
                  if on[col] and f.entry_minute is not None])
    wins, losses = r[r > 0], -r[r < 0]
    payoff = (float(wins.mean() / losses.mean()) if len(wins) and len(losses)
              else 0.0 if len(losses) else None)  # None: no trade, or no loss to divide by
    daily = score.total()[on]
    path = np.cumsum(daily)
    streak = longest = 0
    for x in r:
        streak = streak + 1 if x < 0 else 0
        longest = max(longest, streak)
    return {
        "per_trade": {
            "trades": len(r),
            "mean_r": _round(r.mean()) if len(r) else None,
            "detectable_r": _round(BAR * r.std(ddof=1) / len(r) ** 0.5) if len(r) > 1 else None,
            "win_rate": _round(len(wins) / len(r)) if len(r) else None,
            "avg_win_r": _round(wins.mean()) if len(wins) else None,
            "avg_loss_r": _round(losses.mean()) if len(losses) else None,
            "payoff": None if payoff is None else _round(payoff),
            "under_2r": None if not len(r) else payoff is not None and payoff < TWO_R},
        "path": {
            "worst_day_r": _round(daily.min()) if len(daily) else None,
            "max_drawdown_r": _round((np.maximum.accumulate(np.maximum(path, 0)) - path).max())
            if len(daily) else None,
            "longest_losing_streak": longest}}


def _round(x: float) -> float:
    return round(float(x), 3)
