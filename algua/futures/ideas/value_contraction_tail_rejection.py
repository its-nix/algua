"""A widening price envelope with narrowing accepted value is not a trend auction."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "value_contraction_tail_rejection",
    "family": "reversion",
    "mechanism": "Range-extending traders may mistake thin tail prints for broad repricing. "
    "If a separate later cohort concentrates into a narrower value area inside earlier "
    "value despite a wider price envelope, fade the first rejected outer probe toward "
    "that cohort. The identifying condition is value/range divergence, not VWAP stretch.",
    "source": "original; independent 90-minute close-volume profiles proxy acceptance",
    "params": {"contraction_pct": 75, "room": 24, "stop": 28},
}


def _value(bars):
    profile = {}
    for b in bars:
        key = _t(b.close)
        profile[key] = profile.get(key, 0) + b.volume
    total = sum(profile.values())
    if total <= 0:
        return None
    edges, mass = [], 0
    for price in sorted(profile):
        mass += profile[price]
        while len(edges) < 3 and mass * 100 >= (15, 50, 85)[len(edges)] * total:
            edges.append(price)
    return edges


def rule(bars, ctx, p):
    if len(bars) <= 180:
        return []
    first, later = _value(bars[:90]), _value(bars[90:180])
    if first is None or later is None:
        return []
    lo, _, hi = first
    low, center, high = later
    if (hi <= lo or low < lo or high > hi
            or 100 * (high - low) > p["contraction_pct"] * (hi - lo)):
        return []
    old_range = max(_t(b.high) for b in bars[:90]) - min(_t(b.low) for b in bars[:90])
    new_range = max(_t(b.high) for b in bars[90:180]) - min(_t(b.low) for b in bars[90:180])
    if new_range <= old_range:
        return []
    for i in range(180, min(len(bars), 300)):
        b = bars[i]
        close = _t(b.close)
        if _t(b.high) > hi and close < hi and close - center >= p["room"]:
            return [Candidate(i, -1, p["stop"], close - center)]
        if _t(b.low) < lo and close > lo and center - close >= p["room"]:
            return [Candidate(i, 1, p["stop"], center - close)]
    return []
