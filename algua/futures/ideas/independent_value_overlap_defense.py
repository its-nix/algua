"""Repeated independent value formation, rather than a failed outside auction."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "independent_value_overlap_defense",
    "family": "reversion",
    "mechanism": "Two disjoint trading cohorts accepting the same value area may reveal "
    "persistent two-sided liquidity. Impatient traders testing its shared edge pay a "
    "rotation back inside; no outside acceptance or old-node excursion is required.",
    "source": "original; independent-cohort value overlap, close-volume proxy",
    "params": {"window": 60, "overlap_pct": 60, "room": 24, "stop": 28},
}


def _value(bars):
    profile = {}
    for b in bars:
        price = _t(b.close)
        profile[price] = profile.get(price, 0) + b.volume
    total = sum(profile.values())
    if total <= 0:
        return None
    cumulative, edges = 0, []
    for price in sorted(profile):
        cumulative += profile[price]
        while len(edges) < 2 and cumulative * 100 >= (15, 85)[len(edges)] * total:
            edges.append(price)
    return edges


def rule(bars, ctx, p):
    n = p["window"]
    if n < 1 or len(bars) <= 2 * n:
        return []
    first, second = _value(bars[:n]), _value(bars[n : 2 * n])
    if first is None or second is None:
        return []
    low, high = max(first[0], second[0]), min(first[1], second[1])
    union = max(first[1], second[1]) - min(first[0], second[0])
    if union <= 0 or (high - low) * 100 < p["overlap_pct"] * union:
        return []
    center = (low + high) // 2
    for i in range(2 * n, min(300, len(bars))):
        b = bars[i]
        close, previous = _t(b.close), _t(bars[i - 1].close)
        # A first interior test, not a sustained excursion and re-entry.
        if not low < previous < high:
            return []
        if _t(b.low) <= low < close < center and center - close >= p["room"]:
            return [Candidate(i, 1, p["stop"], center - close)]
        if center < close < high <= _t(b.high) and close - center >= p["room"]:
            return [Candidate(i, -1, p["stop"], close - center)]
    return []
