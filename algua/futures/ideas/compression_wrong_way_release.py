"""A failed compressed-range escape followed by an opposite-edge close."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "compression_wrong_way_release",
    "family": "breakout",
    "mechanism": "Breakout traders entering a tight intraday range's first escape become "
    "trapped if price then crosses the entire box. Their exits beyond the opposite edge can "
    "finance expansion in the second direction.",
    "source": "original; trade opposite-edge escape after a failed close outside, not a wick "
    "sweep reclaim or continuation of a two-sided auction's first accepted escape",
    "params": {"box_minutes": 30, "width_max": 48, "resolve_minutes": 25,
               "stop": 32, "target": 80},
}


def rule(bars, ctx, p):
    n = p["box_minutes"]
    if n < 1:
        return []
    for end in range(60, min(241, len(bars)), 30):
        if end < n:
            continue
        box = bars[end - n : end]
        high, low = max(_t(b.high) for b in box), min(_t(b.low) for b in box)
        if not 8 <= high - low <= p["width_max"]:
            continue
        first = 0
        for i in range(end, min(end + p["resolve_minutes"], len(bars), 300)):
            close = _t(bars[i].close)
            side = 1 if close > high else -1 if close < low else 0
            if first == 0:
                first = side
            elif side == -first:
                return [Candidate(i, side, p["stop"], p["target"])]
    return []
