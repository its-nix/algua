"""Benchmark buyers substitute cash stock for temporary futures exposure."""

from calendar import monthrange
from datetime import timedelta
from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate

META = {
    "id": "month_end_cash_futures_handoff",
    "family": "event",
    "mechanism": "Managers temporarily equitizing incoming contributions with futures may "
    "sell those futures as month-end cash-stock purchases execute. Short the late handoff "
    "independent of market return: sellers are replacing an instrument, not cutting beta.",
    "source": "Original equitization-substitution hypothesis; Gregorian final two weekdays "
    "of each month, known in advance; not a holiday-adjusted exchange calendar",
    "params": {"stop": 40, "target": 64},
}


def rule(bars, ctx, p):
    if len(bars) <= 329:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    remaining = monthrange(day.year, day.month)[1] - day.day
    weekdays_left = sum(
        (day + timedelta(days=k)).weekday() < 5 for k in range(1, remaining + 1)
    )
    if day.weekday() >= 5 or weekdays_left > 1:
        return []
    return [Candidate(329, -1, p["stop"], p["target"])]
