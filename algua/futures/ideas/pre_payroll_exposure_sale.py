"""A pre-announcement demand-for-insurance test, not release-day momentum."""

from datetime import date, timedelta
from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate

META = {
    "id": "pre_payroll_exposure_sale",
    "family": "event",
    "mechanism": "Long-only holders facing payroll jump risk may reduce equity delta before "
    "the overnight information event. Short the afternoon before scheduled payrolls; "
    "risk-constrained sellers would pay, not cash investors chasing the released news.",
    "source": "Original; BLS Employment Situation release calendars, "
    "https://www.bls.gov/schedule/news_release/empsit.htm; 2019-2024 only",
    "params": {"stop": 40, "target": 64},
}

_DAYS = {
    2019: (4, 1, 8, 5, 3, 7, 5, 2, 6, 4, 1, 6),
    2020: (10, 7, 6, 3, 8, 5, 2, 7, 4, 2, 6, 4),
    2021: (8, 5, 5, 2, 7, 4, 2, 6, 3, 8, 5, 3),
    2022: (7, 4, 4, 1, 6, 3, 8, 5, 2, 7, 4, 2),
    2023: (6, 3, 10, 7, 5, 2, 7, 4, 1, 6, 3, 8),
    2024: (5, 2, 8, 5, 3, 7, 5, 2, 6, 4, 1, 6),
}


def rule(bars, ctx, p):
    if len(bars) <= 269:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    tomorrow = day + timedelta(days=1)
    dates = _DAYS.get(tomorrow.year)
    if dates is None:
        return []
    release = date(tomorrow.year, tomorrow.month, dates[tomorrow.month - 1])
    if tomorrow != release:
        return []
    return [Candidate(269, -1, p["stop"], p["target"])]
