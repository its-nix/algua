"""High inventory transfer in a small range, then inventory marked underwater."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "compressed_turnover_overhang",
    "family": "breakout",
    "mechanism": "Heavy two-way turnover without price progress accumulates recently acquired "
    "inventory in a narrow cost interval. A close outside that interval and its range can "
    "force the losing inventory holders to reduce risk, extending the release.",
    "source": "original; elevated turnover during compression, unlike participation-led "
    "displacement or a wrong-way failed breakout; volume is not identified positioning",
    "params": {"window": 30, "compression_pct": 65, "turnover_pct": 120,
               "stop": 36, "target": 96},
}


def rule(bars, ctx, p):
    n = p["window"]
    if n < 5:
        return []
    for i in range(2 * n, min(len(bars), 271)):
        old, box = bars[i - 2 * n:i - n], bars[i - n:i]
        old_width = max(_t(b.high) for b in old) - min(_t(b.low) for b in old)
        high, low = max(_t(b.high) for b in box), min(_t(b.low) for b in box)
        old_volume, volume = sum(b.volume for b in old), sum(b.volume for b in box)
        if old_width <= 0 or old_volume <= 0 or high - low < 8:
            continue
        if 100 * (high - low) > p["compression_pct"] * old_width:
            continue
        if 100 * volume < p["turnover_pct"] * old_volume:
            continue
        close = _t(bars[i].close)
        side = 1 if close > high else -1 if close < low else 0
        if side:
            return [Candidate(i, side, p["stop"], p["target"])]
    return []
