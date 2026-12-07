"""Historical timing of excursion growth selects the response to a midday move."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "volatility_clock_rotation",
    "family": "volatility",
    "mechanism": "If price discovery has recently migrated into the afternoon, delayed "
    "execution demand may carry a new midday move onward. If excursions instead occur "
    "mostly in the morning and dissipate later, midday extrapolators may pay liquidity "
    "providers to warehouse a temporary displacement.",
    "source": "original; clock-specific excursion growth, not first-hour to close momentum",
    "params": {"history": 30, "rotation_pct": 10, "move": 24, "stop": 36, "target": 72},
}


def rule(bars, ctx, p):
    if len(ctx.history) < p["history"] or len(bars) < 210:
        return []
    sample = [s for s in ctx.history[-p["history"] :]
              if s.range > 0 and len(s.moves) > 329]
    if len(sample) < p["history"]:
        return []
    # Compare clock windows within each past session, not recent versus old range levels.
    rotation = median((sum(s.moves[270:330]) - sum(s.moves[60:120]))
                      / (60 * s.range) for s in sample)
    if abs(rotation) * 100 < p["rotation_pct"]:
        return []
    move = _t(bars[209].close) - _t(bars[179].close)
    if abs(move) < p["move"]:
        return []
    side = (1 if move > 0 else -1) * (1 if rotation > 0 else -1)
    return [Candidate(209, side, p["stop"], p["target"])]
