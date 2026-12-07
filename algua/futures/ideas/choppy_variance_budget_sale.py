"""Sell after a large two-sided variance shock, without a preceding selloff signal."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "choppy_variance_budget_sale",
    "family": "volatility",
    "mechanism": "Volatility-targeted equity owners may cut risk even when net prices "
    "have barely moved. A large morning excursion returning near the open identifies "
    "two-sided risk rather than bearish information; delayed risk-budget sales pay a short.",
    "source": "original; intraday risk-budget response hypothesis. Range is only a "
    "volatility proxy; unlike stress_rally_resupply no rising prior regime or relief rally.",
    "params": {"range_pct": 90, "balance_pct": 20, "stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    if len(bars) < 120 or len(ctx.history) < 20:
        return []
    scale = median(s.range for s in ctx.history[-20:])
    prefix = bars[:120]
    width = max(_t(b.high) for b in prefix) - min(_t(b.low) for b in prefix)
    displacement = abs(_t(prefix[-1].close) - _t(prefix[0].open))
    if scale <= 0 or width <= 0 or width * 100 < p["range_pct"] * scale:
        return []
    if displacement * 100 > p["balance_pct"] * width:
        return []
    return [Candidate(119, -1, p["stop"], p["target"])]
