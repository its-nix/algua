"""A second push cannot recruit the participation of the initial shock."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "shock_retest_volume_divergence",
    "family": "reversion",
    "mechanism": "After an urgent shock and pullback, late momentum traders retry the "
    "extreme with less participation. Failure of that second push strands their inventory "
    "and pays the fade; this tests failed recruitment, not immediate volume exhaustion "
    "or the rejected rising-volume opening absorption pattern.",
    "source": "original; failed second-wave recruitment after a liquidity shock",
    "params": {"shock_ticks": 20, "retry_minutes": 12, "stop": 24, "target": 40},
}


def rule(bars, ctx, p):
    # State evolves chronologically; an old event expires before another is armed.
    event = None
    pulled_back = False
    for i in range(30, min(330, len(bars))):
        b = bars[i]
        close = _t(b.close)
        if event is not None:
            start, side, level, volume = event
            if i - start > p["retry_minutes"]:
                event = None
                pulled_back = False
            else:
                extreme = _t(b.high) if side > 0 else _t(b.low)
                if pulled_back and side * (extreme - level) >= 0:
                    if side * (close - level) <= -4 and b.volume * 2 < volume:
                        return [Candidate(i, -side, p["stop"], p["target"])]
                if side * (close - level) <= -8:
                    pulled_back = True
                continue
        move = close - _t(bars[i - 1].close)
        volume = median(x.volume for x in bars[i - 30 : i])
        if abs(move) >= p["shock_ticks"] and volume > 0 and b.volume >= 2 * volume:
            event = (i, 1 if move > 0 else -1, close, b.volume)
    return []
