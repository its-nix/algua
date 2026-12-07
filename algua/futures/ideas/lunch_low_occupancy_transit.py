"""Follow entry into a morning low-occupancy corridor, not escape from a range."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "lunch_low_occupancy_transit",
    "family": "flow",
    "mechanism": "A morning price corridor traversed with little trading may offer little "
    "resting inventory at lunch. Urgent traders entering that corridor may pay continuation "
    "toward the next populated region; this follows movement inside the morning range, "
    "rather than fading toward its modal price or breaking its extremes.",
    "source": "original; equal-width morning close-volume bins, not true volume-at-price",
    "params": {"thin_pct": 45, "room_min": 12, "stop": 20, "target": 40},
}


def rule(bars, ctx, p):
    if len(bars) < 151:
        return []
    low = min(_t(b.low) for b in bars[:150])
    high = max(_t(b.high) for b in bars[:150])
    width = max(1, (high - low + 7) // 8)
    volumes = [0] * 8
    for b in bars[:150]:
        key = min(7, (_t(b.close) - low) // width)
        volumes[key] += b.volume
    for i in range(150, min(270, len(bars))):
        previous, close = _t(bars[i - 1].close), _t(bars[i].close)
        key = (close - low) // width
        if not 1 <= key <= 6:
            continue
        neighbors = min(volumes[key - 1], volumes[key + 1])
        if neighbors <= 0 or volumes[key] * 100 > p["thin_pct"] * neighbors:
            continue
        bottom, top = low + key * width, low + (key + 1) * width
        side = 1 if previous < bottom <= close else -1 if previous >= top > close else 0
        room = top - close if side > 0 else close - bottom
        if side and room >= p["room_min"]:
            return [Candidate(i, side, p["stop"], min(room, p["target"]))]
    return []
