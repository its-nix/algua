"""Separate high-low volatility estimates from close-to-close realized variance."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "range_estimator_risk_sale",
    "family": "volatility",
    "mechanism": "Long-only risk-budget portfolios using high-low volatility estimators "
    "may sell after unusually large within-bar excursions even when closing returns look "
    "quiet. The desk shorts this estimator disagreement before afternoon resizing.",
    "source": "original; Parkinson (1980), The Extreme Value Method for Estimating the "
    "Variance of the Rate of Return, motivates the observable, not the trading rule. "
    "Unlike lagged volatility deleveraging, this isolates current-session range-only risk.",
    "params": {"range_pct": 70, "disagreement": 4, "stop": 36, "target": 56},
}


def rule(bars, ctx, p):
    if len(bars) <= 239 or len(ctx.history) < 20:
        return []
    sample = bars[:240]
    width = max(_t(b.high) for b in sample) - min(_t(b.low) for b in sample)
    normal = median(s.range for s in ctx.history[-20:])
    ranges = sum((_t(b.high) - _t(b.low)) ** 2 for b in sample)
    returns = sum(
        (_t(bars[i].close) - _t(bars[i - 1].close)) ** 2 for i in range(1, 240)
    )
    if normal <= 0 or 100 * width < p["range_pct"] * normal:
        return []
    if returns <= 0 or ranges < p["disagreement"] * returns:
        return []
    return [Candidate(239, -1, p["stop"], p["target"])]
