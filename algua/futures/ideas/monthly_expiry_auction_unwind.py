"""Fade opening settlement pressure, not yesterday's gap or a VWAP stretch."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "monthly_expiry_auction_unwind",
    "family": "event",
    "mechanism": "Monthly AM-settled index-option expiry concentrates settlement and hedge "
    "unwind orders around constituent openings. Temporary opening pressure may reverse once "
    "settlement demand finishes; urgent expiring-position holders pay the desk.",
    "source": "Original; Cboe SPX standard AM-settled monthly options, third-Friday convention, "
    "https://www.cboe.com/tradable_products/sp_500/spx_options/specifications/; "
    "holiday-shifted Thursday expiries deliberately omitted",
    "params": {"observe": 10, "move_min": 8, "stop": 40, "target": 64},
}


def rule(bars, ctx, p):
    n = p["observe"]
    if n < 1 or len(bars) < n:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    if day.weekday() != 4 or not 15 <= day.day <= 21:
        return []
    move = _t(bars[n - 1].close) - _t(bars[0].open)
    if abs(move) < p["move_min"] or move == 0:
        return []
    return [Candidate(n - 1, -1 if move > 0 else 1, p["stop"], p["target"])]
