"""Liquidity provision depends on dispersion of recent risk estimates, not their level."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "volatility_uncertainty_switch",
    "family": "volatility",
    "mechanism": "When recent daily ranges are unstable, passive dealers may distrust their "
    "risk estimates and withdraw, making an urgent directional impulse persist. With stable "
    "risk estimates, replenishing liquidity may instead collect the impulse's concession.",
    "source": "original; range dispersion is a risk-uncertainty proxy, not observed depth",
    "params": {"history": 20, "dispersion_pct": 30, "impulse_pct": 20,
               "stop": 36, "target": 72},
}


def rule(bars, ctx, p):
    if len(ctx.history) < p["history"]:
        return []
    ranges = [s.range for s in ctx.history[-p["history"] :]]
    scale = median(ranges)
    if scale <= 0:
        return []
    dispersion = median(abs(r - scale) for r in ranges) * 100 / scale
    # Abstain around the boundary rather than flip on a one-tick range change.
    if abs(dispersion - p["dispersion_pct"]) < 5:
        return []
    follow = dispersion > p["dispersion_pct"]
    for i in range(59, min(270, len(bars)), 10):
        block = bars[i - 19 : i + 1]
        move = _t(block[-1].close) - _t(block[0].open)
        travel = sum(abs(_t(b.close) - _t(b.open)) for b in block)
        if abs(move) < max(24, scale * p["impulse_pct"] / 100):
            continue
        if 2 * abs(move) < travel:
            continue
        side = (1 if move > 0 else -1) * (1 if follow else -1)
        return [Candidate(i, side, p["stop"], p["target"])]
    return []
