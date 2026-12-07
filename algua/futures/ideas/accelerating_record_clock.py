"""Trend classification by shortening waiting times between equal-price advances."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "accelerating_record_clock",
    "family": "momentum",
    "mechanism": "Liquidity suppliers facing successively faster equal-sized price "
    "advances may exhaust their replenishment capacity. Their inventory reduction can "
    "extend the trend as the time available to recycle each unit of risk shrinks.",
    "source": "original; directional first-passage clock acceleration, not a trailing "
    "support break, opening-range break, large shock, or serial return correlation",
    "params": {"step": 16, "acceleration_pct": 75, "stop": 36, "target": 96},
}


def rule(bars, ctx, p):
    if not bars or p["step"] < 1:
        return []
    origin = _t(bars[0].open)
    levels = {1: origin, -1: origin}
    times = {1: [0], -1: [0]}
    for i, b in enumerate(bars[:270]):
        c = _t(b.close)
        for side in (1, -1):
            if side * (c - levels[side]) < p["step"]:
                continue
            # A jump counts once, not as several zero-duration passages.
            levels[side] = c
            times[side].append(i)
            t = times[side]
            if len(t) < 4 or i < 30:
                continue
            a, btime, last = t[-3] - t[-4], t[-2] - t[-3], t[-1] - t[-2]
            if min(a, btime, last) < 2:
                continue
            if 100 * btime <= p["acceleration_pct"] * a:
                if 100 * last <= p["acceleration_pct"] * btime:
                    return [Candidate(i, side, p["stop"], p["target"])]
    return []
