"""Condition direction on prior sessions' survival of comparable morning excursions."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "excursion_survival_regime",
    "family": "volatility",
    "mechanism": "Persistent hedging demand should preserve morning excursions, whereas "
    "inventory recycling should erase them. Follow a morning displacement when comparable "
    "prior excursions usually grew; fade when they usually shrank, taking the other side "
    "of extrapolating short-horizon traders in the latter regime.",
    "source": "original; unsigned excursion survival, not a measured dealer-gamma position",
    "params": {"history": 40, "margin_pct": 20, "stop": 36, "target": 72},
}


def rule(bars, ctx, p):
    if len(ctx.history) < p["history"] or len(bars) < 90:
        return []
    sample = ctx.history[-p["history"] :]
    scale = median(s.range for s in sample)
    move = _t(bars[89].close) - _t(bars[0].open)
    if scale <= 0 or abs(move) < max(24, scale // 5):
        return []
    # Each historical outcome was fully known before today's open. Normalize for level.
    peers = [s for s in sample if len(s.moves) > 209 and s.range > 0
             and abs(s.moves[89] / s.range - abs(move) / scale) <= 0.20]
    if len(peers) < 8:
        return []
    growth = median((s.moves[209] - s.moves[89]) / max(s.moves[89], 4) for s in peers)
    if abs(growth) * 100 < p["margin_pct"]:
        return []
    side = (1 if move > 0 else -1) * (1 if growth > 0 else -1)
    return [Candidate(89, side, p["stop"], p["target"])]
