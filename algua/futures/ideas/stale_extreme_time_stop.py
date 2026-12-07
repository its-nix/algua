"""Time-based abandonment of a stalled cash-session directional auction."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "stale_extreme_time_stop",
    "family": "flow",
    "mechanism": "Directional intraday speculators may close positions when a substantial "
    "move stops making progress for ninety minutes, even while still profitable. Trade "
    "against the stalled move on first time-budget exhaustion; this is a time-stop cohort, "
    "not a price-stop cascade, recovered-open hedge unwind or VWAP stretch fade.",
    "source": "Original elapsed-time liquidation hypothesis; trader time budgets are "
    "unobserved and ninety minutes is preregistered, not estimated from returns.",
    "params": {"stale_minutes": 90, "move_min": 32, "stop": 40, "target": 64},
}


def rule(bars, ctx, p):
    if not bars:
        return []
    opened = _t(bars[0].open)
    high, low = _t(bars[0].high), _t(bars[0].low)
    high_at = low_at = 0
    for i, bar in enumerate(bars[:330]):
        # Equal retests count as renewed progress: no future extreme is consulted.
        if _t(bar.high) >= high:
            high, high_at = _t(bar.high), i
        if _t(bar.low) <= low:
            low, low_at = _t(bar.low), i
        if i < 120:
            continue
        move = _t(bar.close) - opened
        if move >= p["move_min"] and i - high_at == p["stale_minutes"]:
            return [Candidate(i, -1, p["stop"], p["target"])]
        if move <= -p["move_min"] and i - low_at == p["stale_minutes"]:
            return [Candidate(i, 1, p["stop"], p["target"])]
    return []
