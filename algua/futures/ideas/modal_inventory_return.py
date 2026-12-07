"""Fade a failed excursion away from a concentrated morning inventory node."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "modal_inventory_return",
    "family": "reversion",
    "mechanism": "A concentrated morning trading node may anchor inventory recycling. "
    "An afternoon excursion that turns back without establishing a new node can pay "
    "liquidity suppliers as stranded positions return toward the old inventory price.",
    "source": "original; close-bucket volume-profile proxy, not session VWAP or local-stop sweep",
    "params": {"bucket": 16, "share_pct": 25, "excursion": 40, "stop": 32},
}


def rule(bars, ctx, p):
    if len(bars) < 121 or p["bucket"] < 1:
        return []
    profile = {}
    for b in bars[:120]:
        key = _t(b.close) // p["bucket"]
        profile[key] = profile.get(key, 0) + b.volume
    total = sum(profile.values())
    if not total:
        return []
    node = max(profile, key=lambda key: profile[key])
    if profile[node] * 100 < total * p["share_pct"]:
        return []
    anchor = node * p["bucket"] + p["bucket"] // 2
    armed = 0
    for i in range(120, min(300, len(bars))):
        distance = _t(bars[i].close) - anchor
        if armed == 0 and abs(distance) >= p["excursion"]:
            armed = 1 if distance > 0 else -1
        elif armed and 0 < armed * distance <= p["excursion"] * 3 // 4:
            return [Candidate(i, -armed, p["stop"], abs(distance))]
    return []
