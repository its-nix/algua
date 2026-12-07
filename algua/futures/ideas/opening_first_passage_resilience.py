"""Equal-distance excursions isolate speed of liquidity restoration."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "opening_first_passage_resilience",
    "family": "flow",
    "mechanism": "Opening liquidity can replenish rapidly against one direction but slowly "
    "against the other. Equal-size moves reached systematically faster in one direction "
    "suggest that direction faces less resilient supply; urgent executors pay continuation.",
    "source": "original; endogenous equal-distance first-passage times rather than "
    "paired_impact_asymmetry's fixed-time return per volume or a range breakout",
    "params": {"step": 8, "speed_pct": 60, "stop": 32, "target": 64},
}


def rule(bars, ctx, p):
    if not bars:
        return []
    anchor = _t(bars[0].open)
    began = 0
    durations = {1: [], -1: []}
    for i, bar in enumerate(bars[:60]):
        move = _t(bar.close) - anchor
        if abs(move) < p["step"]:
            continue
        side = 1 if move > 0 else -1
        durations[side].append(i - began + 1)
        anchor, began = _t(bar.close), i + 1
        if i < 19 or min(len(v) for v in durations.values()) < 3:
            continue
        fast = median(durations[side])
        slow = median(durations[-side])
        if 100 * fast <= p["speed_pct"] * slow:
            return [Candidate(i, side, p["stop"], p["target"])]
    return []
