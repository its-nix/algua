"""A directional financing-demand hypothesis before recurring market holidays."""

from datetime import date, timedelta
from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate

META = {
    "id": "preholiday_cash_financing",
    "family": "seasonality",
    "mechanism": "Cash-constrained leveraged holders may reduce equity exposure before "
    "holiday funding and settlement interruptions. Sell during the morning funding window "
    "rather than buying short-hedge retirement or following late thin-market displacement.",
    "source": "original financing conjecture; NYSE recurring holiday conventions, "
    "https://www.nyse.com/markets/hours-calendars ; MLK, Presidents, Memorial, Labor and "
    "Thanksgiving only, two preceding weekdays, no realized closure lookup",
    "params": {"stop": 40, "target": 80},
}


def rule(bars, ctx, p):
    if len(bars) <= 59:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    holidays = []
    for month, weekday, occurrence in ((1, 0, 3), (2, 0, 3), (9, 0, 1), (11, 3, 4)):
        first = date(day.year, month, 1)
        holidays.append(first + timedelta(days=(weekday - first.weekday()) % 7
                                         + 7 * (occurrence - 1)))
    last_may = date(day.year, 5, 31)
    holidays.append(last_may - timedelta(days=last_may.weekday()))
    for holiday in holidays:
        cursor = holiday
        for _ in range(2):
            cursor -= timedelta(days=1)
            while cursor.weekday() >= 5:
                cursor -= timedelta(days=1)
            if cursor == day:
                return [Candidate(59, -1, p["stop"], p["target"])]
    return []
