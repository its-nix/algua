"""Clock-localized high-participation jump acceptance, not range breakout."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "nine_oclock_repricing",
    "family": "event",
    "mechanism": "Some US economic releases arrive at 10:00 ET. A concentrated volume "
    "and price jump that holds its new level may leave slower portfolios still adjusting, "
    "paying continuation; the clock and OHLCV pattern are only a release proxy.",
    "source": "original; 10:00 ET release-time hypothesis, no event-calendar claim",
    "params": {"jump_multiple": 3, "volume_pct": 200, "stop": 32, "target": 80},
}


def rule(bars, ctx, p):
    if len(bars) < 36:
        return []
    baseline = bars[10:30]
    typical_range = median(_t(b.high) - _t(b.low) for b in baseline)
    typical_volume = median(b.volume for b in baseline)
    jump = _t(bars[31].close) - _t(bars[29].close)
    volume = bars[30].volume + bars[31].volume
    if typical_volume <= 0 or volume * 100 < 2 * typical_volume * p["volume_pct"]:
        return []
    if abs(jump) < max(p["stop"], p["jump_multiple"] * typical_range):
        return []
    side = 1 if jump > 0 else -1
    origin = _t(bars[29].close)
    for b in bars[32:35]:
        retained = side * (_t(b.close) - origin)
        if not abs(jump) * 3 / 4 <= retained <= abs(jump) * 3 / 2:
            return []
    return [Candidate(34, side, p["stop"], p["target"])]
