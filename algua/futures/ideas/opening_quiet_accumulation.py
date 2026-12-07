"""Persistent close-location pressure without an opening price breakout."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "opening_quiet_accumulation",
    "family": "flow",
    "mechanism": "A patient institutional parent order repeatedly finishes minutes on one "
    "side while displayed liquidity holds price near the open. Continued execution may pay "
    "an early position before that liquidity is depleted.",
    "source": "original; volume-weighted close-location proxy, not trade-sign classification",
    "params": {"pressure_pct": 45, "stop": 24, "target": 60},
}


def rule(bars, ctx, p):
    if len(bars) < 21:
        return []
    block = bars[:20]
    volume = sum(b.volume for b in block)
    if volume <= 0:
        return []
    pressure = 0.0
    positive = negative = 0
    for b in block:
        high, low, close = _t(b.high), _t(b.low), _t(b.close)
        location = (2 * close - high - low) / max(high - low, 1)
        pressure += b.volume * location
        positive += int(location > 0)
        negative += int(location < 0)
    if abs(pressure) * 100 < p["pressure_pct"] * volume:
        return []
    side = 1 if pressure > 0 else -1
    if (positive if side > 0 else negative) < 15:
        return []
    width = max(_t(b.high) for b in block) - min(_t(b.low) for b in block)
    displacement = side * (_t(block[-1].close) - _t(block[0].open))
    if width < p["stop"] or not 0 <= displacement <= width // 4:
        return []
    return [Candidate(19, side, p["stop"], p["target"])]
