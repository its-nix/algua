"""An attempted return through old value fails before reaching its center."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "value_traverse_veto",
    "family": "flow",
    "mechanism": "Old-value arbitrageurs buy an inward traverse after an outside auction. "
    "If that traverse cannot reach the value midpoint and exits the same edge again, "
    "their liquidation may restart outward discovery. This tests failed reacceptance, "
    "not the rejected successful edge hold or inward value traverse.",
    "source": "original; close-volume value quantiles are an OHLCV proxy",
    "params": {"penetration": 8, "stop": 28, "target": 56},
}


def rule(bars, ctx, p):
    if len(bars) <= 90:
        return []
    profile = {}
    for b in bars[:90]:
        price = _t(b.close)
        profile[price] = profile.get(price, 0) + b.volume
    total = sum(profile.values())
    if total <= 0:
        return []
    edges, mass = [], 0
    for price in sorted(profile):
        mass += profile[price]
        while len(edges) < 2 and mass * 100 >= (15, 85)[len(edges)] * total:
            edges.append(price)
    low, high = edges
    if high - low < 4 * p["penetration"]:
        return []
    middle = (low + high) / 2
    outside, inward = 0, False
    for i in range(90, min(len(bars), 300)):
        close = _t(bars[i].close)
        if outside:
            edge = high if outside > 0 else low
            if outside * (close - middle) <= 0:
                outside, inward = 0, False
            elif outside * (close - edge) <= -p["penetration"]:
                inward = True
            elif inward and outside * (close - edge) > 0:
                return [Candidate(i, outside, p["stop"], p["target"])]
        if not outside:
            outside = 1 if close > high else -1 if close < low else 0
    return []
