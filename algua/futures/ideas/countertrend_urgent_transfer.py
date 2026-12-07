"""Fade high-participation countertrend inventory transfer, not a quiet pullback."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "countertrend_urgent_transfer",
    "family": "reversion",
    "mechanism": "A sustained parent-order imbalance may absorb an abrupt opposing "
    "forced liquidation at a concession. Fade a high-volume countertrend shock while "
    "the preceding drive remains intact. Unlike quiet_counterflow_resumption, this "
    "buys urgent opposing flow immediately, not low-volume profit taking after resumption.",
    "source": "original; persistent demand absorbing forced counterflow hypothesis",
    "params": {"drive_ticks": 40, "shock_ticks": 16, "stop": 28, "target": 40},
}


def rule(bars, ctx, p):
    for i in range(45, min(330, len(bars))):
        origin = _t(bars[i - 30].close)
        drive = _t(bars[i - 1].close) - origin
        travel = sum(
            abs(_t(bars[j].close) - _t(bars[j - 1].close))
            for j in range(i - 29, i)
        )
        if abs(drive) < p["drive_ticks"] or 3 * abs(drive) < travel:
            continue
        side = 1 if drive > 0 else -1
        shock = _t(bars[i].close) - _t(bars[i - 1].close)
        typical = median(b.volume for b in bars[i - 30 : i])
        if typical <= 0 or bars[i].volume * 2 < 3 * typical:
            continue
        if side * shock <= -p["shock_ticks"] and 2 * abs(shock) <= abs(drive):
            return [Candidate(i, side, p["stop"], p["target"])]
    return []
