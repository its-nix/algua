"""Compression aligns the range boundaries watched by different holding horizons."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "nested_horizon_stop_alignment",
    "family": "breakout",
    "mechanism": "When short and long intraday ranges share both boundaries, stops of "
    "different-horizon traders may cluster at the same prices. A simultaneous escape can "
    "force synchronized covering or liquidation rather than one cohort's routine turnover.",
    "source": "original; nested-horizon boundary alignment, not NR7, heavy turnover, "
    "a failed first breakout, or repeated lunch barrier touches; stop locations are unobserved",
    "params": {"window": 20, "alignment": 8, "width_max": 56, "stop": 32, "target": 88},
}


def rule(bars, ctx, p):
    n = p["window"]
    if n < 2:
        return []
    for i in range(3 * n, min(len(bars), 285)):
        short, long = bars[i - n:i], bars[i - 3 * n:i]
        sh, sl = max(_t(b.high) for b in short), min(_t(b.low) for b in short)
        lh, ll = max(_t(b.high) for b in long), min(_t(b.low) for b in long)
        if not 12 <= lh - ll <= p["width_max"]:
            continue
        if lh - sh > p["alignment"] or sl - ll > p["alignment"]:
            continue
        c = _t(bars[i].close)
        side = 1 if c > lh else -1 if c < ll else 0
        if side:
            return [Candidate(i, side, p["stop"], p["target"])]
    return []
