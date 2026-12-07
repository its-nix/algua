"""Continue only after a high-participation opposing auction is completely erased."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "aggressive_counterattack_failure",
    "family": "momentum",
    "mechanism": "Aggressive countertrend traders who cannot retain even a high-volume "
    "countermove become trapped and must exit with the original direction. Unlike quiet "
    "counterflow resumption, this requires an active opposing auction, not absent opposition.",
    "source": "original; failed aggressive counterauction hypothesis",
    "params": {"trend": 24, "counter": 12, "stop": 32, "target": 64},
}


def rule(bars, ctx, p):
    for i in range(45, min(270, len(bars))):
        origin = _t(bars[i - 40].close)
        peak = _t(bars[i - 10].close)
        turn = _t(bars[i - 5].close)
        trend = peak - origin
        if abs(trend) < p["trend"]:
            continue
        side = 1 if trend > 0 else -1
        if side * (peak - turn) < p["counter"]:
            continue
        baseline = sum(b.volume for b in bars[i - 40 : i - 10])
        attack = sum(b.volume for b in bars[i - 9 : i - 4])
        if baseline <= 0 or attack * 6 < baseline * 2:
            continue
        if side * (_t(bars[i].close) - peak) >= 0:
            return [Candidate(i, side, p["stop"], p["target"])]
    return []
