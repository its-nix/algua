"""Fade clock-deadline impact, not a volume-collapse or recovery signal."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "hour_boundary_impact_release",
    "family": "reversion",
    "mechanism": "Hourly execution deadlines may concentrate urgency in the final five minutes "
    "of an hour. Liquidity providers can be paid by reversing that temporary impact immediately "
    "after the boundary. The identifying restriction is clock timing, without a volume cliff, "
    "local extreme sweep or observed recovery requirement.",
    "source": "original; clock-deadline execution hypothesis, actual parent orders unavailable",
    "params": {"impulse": 24, "stop": 32, "target": 48},
}


def rule(bars, ctx, p):
    # 10:00, 11:00, 12:00, 13:00 CT: first completed minute after each boundary.
    # 09:00 is excluded because major scheduled releases contaminate the clock test.
    for i in (90, 150, 210, 270):
        if i >= len(bars):
            break
        move = _t(bars[i - 1].close) - _t(bars[i - 5].open)
        earlier = _t(bars[i - 6].close) - _t(bars[i - 10].open)
        if abs(move) < p["impulse"] or abs(move) <= 2 * abs(earlier):
            continue
        return [Candidate(i, -1 if move > 0 else 1, p["stop"], p["target"])]
    return []
