"""Repeated tests with shallower retreats proxy depletion of a passive barrier."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "lunch_barrier_depletion",
    "family": "breakout",
    "mechanism": "Repeated lunch tests of a fixed barrier with shrinking retreats may consume "
    "a finite passive order. Remaining aggressive demand then pays continuation through it. "
    "Unlike opening absorption, this buys depletion rather than selling replenishment; "
    "unlike two-sided auction escape it needs sequential one-sided pressure, not balance.",
    "source": "original; OHLC barrier-depletion hypothesis, no observed queue sizes",
    "params": {"tolerance": 6, "retreat_min": 12, "stop": 24, "target": 48},
}


def rule(bars, ctx, p):
    if len(bars) < 171:
        return []
    upper = max(_t(b.high) for b in bars[120:150])
    lower = min(_t(b.low) for b in bars[120:150])
    # Independent state for each side; each test requires an intervening retreat.
    states = {1: [0, None, 0, False], -1: [0, None, 0, False]}
    for i in range(150, min(270, len(bars))):
        close = _t(bars[i].close)
        for side, barrier in ((1, upper), (-1, lower)):
            tests, previous_depth, depth, retreat = states[side]
            distance = side * (close - barrier)
            if distance > p["tolerance"]:
                if tests >= 3:
                    return [Candidate(i, side, p["stop"], p["target"])]
                states[side] = [0, None, 0, False]
                continue
            depth = max(depth, -distance)
            retreat = retreat or depth >= p["retreat_min"]
            if distance >= -p["tolerance"] and (tests == 0 or retreat):
                if tests and previous_depth is not None and depth >= previous_depth:
                    tests = 1
                else:
                    tests += 1
                previous_depth = depth if tests > 1 else None
                depth, retreat = 0, False
            states[side] = [tests, previous_depth, depth, retreat]
    return []
