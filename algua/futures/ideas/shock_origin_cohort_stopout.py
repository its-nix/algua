"""Trade forced exits beyond the origin of a fully reversed participation shock."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "shock_origin_cohort_stopout",
    "family": "flow",
    "mechanism": "High-participation impulse chasers are all adversely marked after "
    "price crosses the impulse's entire range. Their protective exits may extend the "
    "reversal beyond the original price. Unlike impact fades this waits until repair is "
    "complete and targets an overshoot; unlike closing_recent_cohort_loss it isolates "
    "one shock's range and has no closing-window assumption.",
    "source": "original; impulse-cohort stop liquidation beyond completed impact repair",
    "params": {"shock_ticks": 20, "expiry": 15, "stop": 24, "target": 40},
}


def rule(bars, ctx, p):
    event = None
    for i in range(30, min(330, len(bars))):
        b = bars[i]
        close = _t(b.close)
        if event is not None:
            start, side, origin = event
            if i - start > p["expiry"]:
                event = None
            elif side * (close - origin) <= -4:
                return [Candidate(i, -side, p["stop"], p["target"])]
            else:
                continue
        move = close - _t(bars[i - 1].close)
        typical = median(x.volume for x in bars[i - 30 : i])
        if abs(move) >= p["shock_ticks"] and typical > 0 and b.volume >= 2 * typical:
            side = 1 if move > 0 else -1
            origin = min(_t(b.low), _t(bars[i - 1].close)) if side > 0 else max(
                _t(b.high), _t(bars[i - 1].close)
            )
            event = (i, side, origin)
    return []
