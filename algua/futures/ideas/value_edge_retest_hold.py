"""Trade a retested value edge, not the initial escape from a price range."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "value_edge_retest_hold",
    "family": "flow",
    "mechanism": "After volume accepts outside morning value, patient execution programs "
    "may defend its old edge. Countertrend traders selling that successful retest pay "
    "renewed price discovery; the entry requires a pullback, not a range breakout.",
    "source": "original; auction-value hypothesis using close-volume quantiles, not true VAP",
    "params": {"build": 90, "accept": 8, "stop": 28, "target": 64},
}


def rule(bars, ctx, p):
    n, wait = p["build"], p["accept"]
    if n < 1 or wait < 1 or len(bars) <= n:
        return []
    profile = {}
    for b in bars[:n]:
        key = _t(b.close)
        profile[key] = profile.get(key, 0) + b.volume
    total = sum(profile.values())
    if total <= 0:
        return []
    cumulative, low, high = 0, None, None
    for price in sorted(profile):
        cumulative += profile[price]
        if low is None and cumulative * 100 >= 15 * total:
            low = price
        if high is None and cumulative * 100 >= 85 * total:
            high = price
    if low is None or high is None or high - low < p["stop"]:
        return []
    side, count, previous_zone = 0, 0, 0
    for i in range(n, min(300, len(bars))):
        close = _t(bars[i].close)
        if side:
            edge = high if side > 0 else low
            extreme = _t(bars[i].low if side > 0 else bars[i].high)
            if side * (close - edge) <= 0:
                side, count = 0, 0
            elif side * (extreme - edge) <= 0:
                return [Candidate(i, side, p["stop"], p["target"])]
        else:
            zone = 1 if close > high else -1 if close < low else 0
            count = count + 1 if zone == previous_zone else 1
            if zone and count >= wait:
                side = zone
        previous_zone = 1 if close > high else -1 if close < low else 0
    return []
