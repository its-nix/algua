"""Test directional price discovery after monthly options expire, not expiry-day fading."""

from datetime import date, timedelta
from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "post_expiry_hedge_release",
    "family": "event",
    "mechanism": "If expiring monthly options had supported stabilizing dealer hedges, "
    "their removal can let new cash demand propagate on the following Monday and Tuesday. "
    "Join the first-hour direction after expiry, not expiry-day inventory reversal.",
    "source": "original conditional gamma-release hypothesis; gamma sign is unobserved. "
    "Cboe standard monthly equity/index options third-Friday expiration convention: "
    "https://www.cboe.com/about/administration/holiday/ . Holiday-shifted Thursday "
    "expiries retain the same following Monday/Tuesday window.",
    "params": {"move_min": 16, "stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    if len(bars) < 60:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    first = date(day.year, day.month, 1)
    nominal_expiry = first + timedelta(days=(4 - first.weekday()) % 7 + 14)
    if (day - nominal_expiry).days not in (3, 4):
        return []
    move = _t(bars[59].close) - _t(bars[0].open)
    if abs(move) < p["move_min"] or move == 0:
        return []
    return [Candidate(59, 1 if move > 0 else -1, p["stop"], p["target"])]
