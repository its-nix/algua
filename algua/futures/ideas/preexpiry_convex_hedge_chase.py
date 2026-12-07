"""Test pre-expiration convex hedging, without claiming observed dealer positioning."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "preexpiry_convex_hedge_chase",
    "family": "event",
    "mechanism": "Before standard monthly expiration, short-gamma inventory may force "
    "hedgers to chase an established morning move as delta sensitivity rises. Follow the "
    "morning displacement Monday through Thursday of expiry week, not an expiry-day pin.",
    "source": "original hypothesis; standard third-Friday convention: "
    "https://www.cboe.com/tradable_products/sp_500/spx_options/specifications/ . "
    "Uses nominal expiry week only; does not assert holiday-adjusted settlement dates.",
    "params": {"move_min": 32, "stop": 40, "target": 80},
}


def rule(bars, ctx, p):
    if len(bars) < 90:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    if day.weekday() > 3:
        return []
    friday = day + timedelta(days=4 - day.weekday())
    if not 15 <= friday.day <= 21:
        return []
    move = _t(bars[89].close) - _t(bars[0].open)
    if abs(move) < p["move_min"]:
        return []
    return [Candidate(89, 1 if move > 0 else -1, p["stop"], p["target"])]
