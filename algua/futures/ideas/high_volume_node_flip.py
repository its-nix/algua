"""A heavy inventory node changes from support to resistance, or vice versa."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "high_volume_node_flip",
    "family": "flow",
    "mechanism": "Crossing a heavily traded inventory node puts its incumbent holders "
    "underwater. A failed reclaim lets their breakeven exits reinforce the new direction; "
    "trade away from the node, opposite to the rejected modal-inventory-return hypothesis.",
    "source": "original; frozen morning close-volume node and inventory role reversal",
    "params": {"bucket": 16, "share_pct": 20, "stop": 28, "target": 56},
}


def rule(bars, ctx, p):
    if len(bars) <= 90 or p["bucket"] < 1:
        return []
    profile = {}
    for b in bars[:90]:
        key = _t(b.close) // p["bucket"]
        profile[key] = profile.get(key, 0) + b.volume
    total = sum(profile.values())
    if total <= 0:
        return []
    node = max(sorted(profile), key=lambda k: profile[k])
    if profile[node] * 100 < p["share_pct"] * total:
        return []
    low, high = node * p["bucket"], (node + 1) * p["bucket"]
    origin, side, crossed = 0, 0, 0
    for i in range(90, min(300, len(bars))):
        close = _t(bars[i].close)
        zone = 1 if close >= high else -1 if close < low else 0
        if not origin and zone:
            origin = zone
        elif not side and zone == -origin and origin:
            side, crossed = zone, i
        elif side and i > crossed:
            edge = high if side > 0 else low
            touch = _t(bars[i].low if side > 0 else bars[i].high)
            if zone == origin:
                origin, side = zone, 0
            elif zone == side and side * (touch - edge) <= 0:
                return [Candidate(i, side, p["stop"], p["target"])]
    return []
