"""A rapidly traversed price corridor, not an actual gap in consecutive trades."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "displacement_corridor_reauction",
    "family": "reversion",
    "mechanism": "An urgent sweep can traverse a wide corridor in one minute without "
    "establishing two-sided acceptance. If price reenters it shortly afterwards, deferred "
    "passive interest may pull the auction through the corridor, reversing the sweep's impact.",
    "source": "original; nonadjacent range separation, not open/previous-close discontinuity",
    "params": {"corridor_min": 28, "expiry_minutes": 20, "stop": 32, "target": 56},
}


def rule(bars, ctx, p):
    corridors = []
    for i in range(2, min(270, len(bars))):
        close = _t(bars[i].close)
        for born, side, lower, upper in corridors:
            if not 1 <= i - born <= p["expiry_minutes"]:
                continue
            if side == 1 and lower < close < upper:
                return [Candidate(i, -1, p["stop"], p["target"])]
            if side == -1 and lower < close < upper:
                return [Candidate(i, 1, p["stop"], p["target"])]
        corridors = [c for c in corridors if i - c[0] < p["expiry_minutes"]]
        if i < 15:
            continue
        lower, upper = _t(bars[i - 2].high), _t(bars[i].low)
        if upper - lower >= p["corridor_min"]:
            corridors.append((i, 1, lower, upper))
        lower, upper = _t(bars[i].high), _t(bars[i - 2].low)
        if upper - lower >= p["corridor_min"]:
            corridors.append((i, -1, lower, upper))
    return []
