"""An unsigned overnight jump enters a risk budget before cash volatility does."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "overnight_jump_risk_budget",
    "family": "volatility",
    "mechanism": "Long-only volatility-target books may cut exposure after a large overnight "
    "squared return, including an upward jump. Selling at the first hourly risk refresh could "
    "pay a short independently of whether yesterday's close is above or below the market.",
    "source": "original; unlike lagged_volatility_deleveraging this uses today's discontinuity, "
    "not yesterday's range; unlike overnight_uncertainty_release it sells risk rather than "
    "following an auction breakout. Actual mandate refresh times are unobserved.",
    "params": {"gap_pct": 60, "decision": 60, "stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    n = p["decision"]
    if n < 1 or len(bars) < n or ctx.prior_close is None or len(ctx.history) < 20:
        return []
    scale = median(s.range for s in ctx.history[-20:])
    gap = _t(bars[0].open) - ctx.prior_close
    if scale <= 0 or abs(gap) * 100 < p["gap_pct"] * scale:
        return []
    return [Candidate(n - 1, -1, p["stop"], p["target"])]
