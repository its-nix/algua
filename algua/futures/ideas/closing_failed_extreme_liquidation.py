"""A failed late range extension traps inventory against a same-day liquidation clock."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "closing_failed_extreme_liquidation",
    "family": "reversion",
    "mechanism": "Intraday traders buying a fresh session high or selling a fresh low "
    "after 14:00 CT have little time to carry a failed breakout. Re-entry into the old "
    "range can force liquidation that pays a trader taking the opposite side.",
    "source": "original; closing inventory-deadline hypothesis, not a calendar rebalance "
    "or a calm-regime VWAP stretch",
    "params": {"failure_ticks": 6, "stop": 24, "target": 40},
}


def rule(bars, ctx, p):
    if len(bars) < 331:
        return []
    high = max(_t(b.high) for b in bars[:330])
    low = min(_t(b.low) for b in bars[:330])
    upper = lower = None
    for i in range(330, min(370, len(bars))):
        b = bars[i]
        # A close beyond the extreme, rather than a wick, establishes trapped inventory.
        close = _t(b.close)
        if upper is not None and close <= upper - p["failure_ticks"]:
            return [Candidate(i, -1, p["stop"], p["target"])]
        if lower is not None and close >= lower + p["failure_ticks"]:
            return [Candidate(i, 1, p["stop"], p["target"])]
        if upper is None and close > high:
            upper = high
        if lower is None and close < low:
            lower = low
        high = max(high, _t(b.high))
        low = min(low, _t(b.low))
    return []
