"""Sell a failed relief rally while multi-session risk budgets are contracting."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "stress_rally_resupply",
    "family": "volatility",
    "mechanism": "Risk-budgeted longs facing a rising volatility regime may sell rallies "
    "rather than complete liquidation at the open. A substantial selloff followed by a "
    "relief rally and renewed selling offers entry against their remaining supply.",
    "source": "original; asymmetric deleveraging hypothesis, not measured fund flows",
    "params": {"history": 60, "stress_pct": 120, "move_pct": 20, "stop": 32, "target": 64},
}


def rule(bars, ctx, p):
    if len(ctx.history) < p["history"] or not bars:
        return []
    baseline = median(s.range for s in ctx.history[-p["history"] :])
    recent = median(s.range for s in ctx.history[-5:])
    if baseline <= 0 or recent * 100 < baseline * p["stress_pct"]:
        return []
    opening = _t(bars[0].open)
    low = opening
    rally_high = None
    threshold = max(16, int(recent * p["move_pct"] / 100))
    for i, b in enumerate(bars[:270]):
        close = _t(b.close)
        if close < low:
            low, rally_high = close, None
        if i < 30 or opening - low < threshold:
            continue
        if close - low >= threshold // 2:
            rally_high = close if rally_high is None else max(rally_high, close)
        if rally_high is not None and close <= rally_high - max(4, threshold // 4):
            return [Candidate(i, -1, p["stop"], p["target"])]
    return []
