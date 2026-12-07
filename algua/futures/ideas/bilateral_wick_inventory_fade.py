"""Fade a new edge approach only after repeated rejection on both sides of an auction."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "bilateral_wick_inventory_fade",
    "family": "reversion",
    "mechanism": "Repeated upper and lower wick rejection with central closes suggests "
    "liquidity suppliers are replenishing both sides rather than abandoning one. Fade a "
    "subsequent edge approach as impatient traders again pay for immediacy; unlike an "
    "auction escape or single stop sweep, bilateral replenishment is required first.",
    "source": "original; bilateral wick replenishment proxy without order-book evidence",
    "params": {"window": 40, "edge_pct": 20, "stop": 32, "target": 56},
}


def rule(bars, ctx, p):
    n = p["window"]
    for i in range(max(n, 60), min(300, len(bars)), 5):
        sample = bars[i - n : i]
        high, low = max(_t(b.high) for b in sample), min(_t(b.low) for b in sample)
        width = high - low
        if width < p["target"]:
            continue
        upper = lower = central = 0
        for b in sample:
            o, c, h, lo = _t(b.open), _t(b.close), _t(b.high), _t(b.low)
            upper += int(h >= high - width / 4 and h - max(o, c) >= width / 10)
            lower += int(lo <= low + width / 4 and min(o, c) - lo >= width / 10)
            central += int(low + width / 4 <= c <= high - width / 4)
        if min(upper, lower) < 2 or central * 2 < n:
            continue
        close = _t(bars[i].close)
        if not low < close < high:
            continue
        if 100 * (high - close) <= p["edge_pct"] * width:
            return [Candidate(i, -1, p["stop"], p["target"])]
        if 100 * (close - low) <= p["edge_pct"] * width:
            return [Candidate(i, 1, p["stop"], p["target"])]
    return []
