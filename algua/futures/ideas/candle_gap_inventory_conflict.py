"""Separate between-minute repricing from within-minute execution pressure."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "candle_gap_inventory_conflict",
    "family": "flow",
    "mechanism": "Repeated within-minute buying against downward between-minute price "
    "resets may reveal a persistent allocator absorbing dealer quote concessions (and vice "
    "versa). Follow aggregate candle bodies only when the net return has the opposite sign.",
    "source": "Original; OHLC decomposition, not observed signed order flow; sensitive to "
    "last-trade/first-trade bounce and minute-bar construction",
    "params": {"body_min": 24, "stop": 40, "target": 64},
}


def rule(bars, ctx, p):
    for end in (59, 119, 179, 239, 299):
        if end >= len(bars):
            break
        window = bars[end - 59 : end + 1]
        bodies = sum(_t(b.close) - _t(b.open) for b in window)
        net = _t(window[-1].close) - _t(window[0].open)
        if abs(bodies) >= p["body_min"] and bodies * net < 0:
            return [Candidate(end, 1 if bodies > 0 else -1, p["stop"], p["target"])]
    return []
