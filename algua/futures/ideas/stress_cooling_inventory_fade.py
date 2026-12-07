"""Fade renewed urgency when a still-elevated volatility regime is cooling."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "stress_cooling_inventory_fade",
    "family": "volatility",
    "mechanism": "After an elevated-volatility episode begins cooling, stale defensive "
    "orders can overpay for immediacy while liquidity providers regain capacity. Fade a "
    "large open-relative displacement only after it starts retracing.",
    "source": "original; post-stress liquidity replenishment, not calm-regime VWAP reversion",
    "params": {"history": 60, "cool_pct": 80, "stretch_pct": 30, "stop": 32, "target": 56},
}


def rule(bars, ctx, p):
    if len(ctx.history) < p["history"] or not bars:
        return []
    scale = median(s.range for s in ctx.history[-p["history"] :])
    recent = median(s.range for s in ctx.history[-3:])
    stress = median(s.range for s in ctx.history[-10:-3])
    if scale <= 0 or stress <= scale or recent * 100 > stress * p["cool_pct"]:
        return []
    origin = _t(bars[0].open)
    threshold = max(24, int(scale * p["stretch_pct"] / 100))
    upper = lower = origin
    for i, b in enumerate(bars[:270]):
        close = _t(b.close)
        upper, lower = max(upper, close), min(lower, close)
        if i < 45:
            continue
        reversal = max(6, threshold // 4)
        if upper - origin >= threshold and origin + threshold // 2 <= close <= upper - reversal:
            return [Candidate(i, -1, p["stop"], p["target"])]
        if origin - lower >= threshold and lower + reversal <= close <= origin - threshold // 2:
            return [Candidate(i, 1, p["stop"], p["target"])]
    return []
