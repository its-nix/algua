"""Test completion of anticipatory buying, not continuation of subscription demand."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "month_start_anticipator_exit",
    "family": "seasonality",
    "mechanism": "Traders positioned ahead of expected month-start subscriptions may sell "
    "their inventory after the opening deployment. Short a morning premium once its latest "
    "half hour stops advancing, testing anticipator exit rather than the subscription bid.",
    "source": "original; competing completion hypothesis motivated by the turn-of-month "
    "literature (McConnell and Xu, 2008); no claim that their paper establishes intraday reversal",
    "params": {"premium": 8, "stop": 40, "target": 80},
}


def rule(bars, ctx, p):
    if len(bars) <= 119:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    ordinal = sum((day - timedelta(days=k)).weekday() < 5 for k in range(day.day))
    if day.weekday() >= 5 or ordinal > 3:
        return []
    opening = _t(bars[0].open)
    for i in (59, 89, 119):
        close = _t(bars[i].close)
        if close - opening >= p["premium"] and close < _t(bars[i - 30].close):
            return [Candidate(i, -1, p["stop"], p["target"])]
    return []
