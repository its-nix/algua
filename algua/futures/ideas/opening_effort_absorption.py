"""Opening directional effort stalls despite rising volume, then reverses."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "opening_effort_absorption",
    "family": "flow",
    "mechanism": "Urgent opening buyers or sellers meet replenishing passive inventory. "
    "After rising volume produces little extra progress, their retreat pays the opposite side.",
    "source": "original; OHLCV absorption proxy, not observed signed order flow",
    "params": {"move_min": 24, "volume_pct": 125, "stop": 24, "target": 48},
}


def rule(bars, ctx, p):
    if len(bars) < 16:
        return []
    initial = _t(bars[4].close) - _t(bars[0].open)
    if abs(initial) < p["move_min"]:
        return []
    side = 1 if initial > 0 else -1
    first_volume = sum(b.volume for b in bars[:5])
    stall_volume = sum(b.volume for b in bars[5:10])
    progress = side * (_t(bars[9].close) - _t(bars[4].close))
    if first_volume <= 0 or stall_volume * 100 < first_volume * p["volume_pct"]:
        return []
    if not 0 <= progress <= abs(initial) // 4:
        return []
    low = min(_t(b.low) for b in bars[5:10])
    high = max(_t(b.high) for b in bars[5:10])
    for i in range(10, min(25, len(bars))):
        close = _t(bars[i].close)
        if (side > 0 and close < low) or (side < 0 and close > high):
            return [Candidate(i, -side, p["stop"], p["target"])]
    return []
