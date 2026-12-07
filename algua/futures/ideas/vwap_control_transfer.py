"""Trade a persistent VWAP-side reversal after the old side loses a retest."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "vwap_control_transfer",
    "family": "flow",
    "mechanism": "Participants defending a profitable morning inventory can become losing "
    "holders after price changes sides of their volume-weighted cost. A failed recovery of "
    "that cost may trigger liquidation in the new direction, rather than a return to VWAP.",
    "source": "original; benchmark control transfer, not calm-regime VWAP stretch reversion",
    "params": {"residence": 30, "hold": 10, "stop": 32, "target": 72},
}


def rule(bars, ctx, p):
    pv = volume = 0
    deviations = []
    n, hold = p["residence"], p["hold"]
    if min(n, hold) < 1:
        return []
    for i, b in enumerate(bars[:300]):
        pv += (_t(b.high) + _t(b.low) + _t(b.close)) * b.volume
        volume += b.volume
        vwap = pv / (3 * volume) if volume else _t(b.close)
        deviations.append(_t(b.close) - vwap)
        if i < max(60, n + hold):
            continue
        old = deviations[i - hold - n : i - hold]
        new = deviations[i - hold : i]
        for side in (1, -1):
            if not all(side * d < 0 for d in old) or not all(side * d > 0 for d in new):
                continue
            # Current bar touches the benchmark but closes back on the new side.
            touch = _t(b.low) <= vwap if side == 1 else _t(b.high) >= vwap
            if touch and side * deviations[-1] >= 4:
                return [Candidate(i, side, p["stop"], p["target"])]
    return []
