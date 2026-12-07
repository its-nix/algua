"""Fade the second leg of a two-way 09:00 CT repricing, not its first impulse."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "nine_oclock_double_displacement",
    "family": "reversion",
    "mechanism": "Around the 09:00 CT information window, two opposing rapid repricings "
    "can liquidate both fast directional cohorts. Fade the second displacement after "
    "it crosses the pre-window price, betting that whipsawed hedgers paid excess impact. "
    "Unlike nine_oclock_repricing this requires a two-sided path and opposes its last leg.",
    "source": "original; fixed daily 09:00 CT window, no inferred release dates or surprises",
    "params": {"shock_ticks": 16, "window": 12, "stop": 28, "target": 32},
}


def rule(bars, ctx, p):
    if len(bars) <= 30:
        return []
    anchor = _t(bars[29].close)
    first_side = 0
    for i in range(30, min(30 + p["window"], len(bars), 330)):
        close = _t(bars[i].close)
        displacement = close - anchor
        if not first_side:
            if abs(displacement) >= p["shock_ticks"]:
                first_side = 1 if displacement > 0 else -1
            continue
        move = close - _t(bars[i - 1].close)
        if first_side * displacement <= -p["shock_ticks"]:
            if first_side * move <= -p["shock_ticks"]:
                return [Candidate(i, first_side, p["stop"], p["target"])]
    return []
