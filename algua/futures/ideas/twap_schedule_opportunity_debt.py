"""A price-sensitive equal-time schedule differs from a participation schedule."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "twap_schedule_opportunity_debt",
    "family": "flow",
    "mechanism": "Price-capped equal-time execution programs may defer slices during "
    "long unfavorable excursions from their arrival price. A late return to that arrival "
    "price releases accumulated buy or sell demand, paying a bounce away from the anchor.",
    "source": "original; unobserved parent-order backlog proxy. Unlike participation "
    "debt this uses elapsed time, not volume drought/restart; unlike prior-mark recross "
    "it uses the current cash arrival price and asymmetric time spent away from it.",
    "params": {"away": 16, "occupancy_pct": 65, "stop": 28, "target": 48},
}


def rule(bars, ctx, p):
    if len(bars) <= 240:
        return []
    anchor = _t(bars[0].open)
    past = [_t(b.close) - anchor for b in bars[:240]]
    above = sum(x >= p["away"] for x in past)
    below = sum(x <= -p["away"] for x in past)
    if 100 * max(above, below) < p["occupancy_pct"] * len(past):
        return []
    side = 1 if above > below else -1
    # Buyers wait below the prevailing market; sellers wait above it.
    if side * past[-1] < p["away"]:
        return []
    for i in range(240, min(330, len(bars))):
        distance = side * (_t(bars[i].close) - anchor)
        if distance < -p["away"]:
            return []
        if distance <= 0:
            return [Candidate(i, side, p["stop"], p["target"])]
    return []
