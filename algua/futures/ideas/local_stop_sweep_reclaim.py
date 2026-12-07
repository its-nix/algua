"""An intraminute sweep of a known local boundary closes back inside."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "local_stop_sweep_reclaim",
    "family": "reversion",
    "mechanism": "Stops clustered beyond a recent range supply price-insensitive orders. "
    "A high-volume wick that closes back inside suggests those orders exhausted; their "
    "temporary concession pays the fade. No accepted breakout or late liquidation clock.",
    "source": "original; OHLCV proxy for stop consumption, not observed stop orders",
    "params": {"sweep_ticks": 12, "volume_pct": 180, "stop": 24, "target": 36},
}


def rule(bars, ctx, p):
    for i in range(30, min(330, len(bars))):
        prior = bars[i - 30 : i]
        high = max(_t(b.high) for b in prior)
        low = min(_t(b.low) for b in prior)
        volume = median(b.volume for b in prior)
        b = bars[i]
        if volume <= 0 or b.volume * 100 < volume * p["volume_pct"]:
            continue
        close = _t(b.close)
        upper = _t(b.high) - high >= p["sweep_ticks"] and low < close <= high - 4
        lower = low - _t(b.low) >= p["sweep_ticks"] and low + 4 <= close < high
        # A two-sided sweep provides no directional inventory inference.
        if upper and not lower:
            return [Candidate(i, -1, p["stop"], p["target"])]
        if lower and not upper:
            return [Candidate(i, 1, p["stop"], p["target"])]
    return []
