"""Look for directional volume pulses recurring on a half-hour execution clock."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "repeated_clock_slice_pressure",
    "family": "flow",
    "mechanism": "Large parent orders sometimes execute on recurring clock intervals. "
    "Two aligned, unusually active half-hour pulses may reveal unfinished parent demand; "
    "following the second pulse seeks payment from subsequent slices.",
    "source": "original; periodic execution footprint hypothesis, no observed parent-order data",
    "params": {"volume_pct": 140, "move_min": 6, "stop": 24, "target": 48},
}


def rule(bars, ctx, p):
    for i in range(59, min(300, len(bars)), 30):
        sides = []
        for end in (i - 30, i):
            pulse = bars[end - 2 : end + 1]
            baseline = bars[end - 14 : end - 2]
            volume = sum(b.volume for b in baseline)
            move = _t(pulse[-1].close) - _t(pulse[0].open)
            if volume <= 0 or sum(b.volume for b in pulse) * 400 < volume * p["volume_pct"]:
                break
            if abs(move) < p["move_min"]:
                break
            sides.append(1 if move > 0 else -1)
        if len(sides) == 2 and sides[0] == sides[1]:
            return [Candidate(i, sides[0], p["stop"], p["target"])]
    return []
