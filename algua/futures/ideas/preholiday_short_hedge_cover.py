"""Pre-announced holiday windows; no dependence on missing future sessions."""

from datetime import date, timedelta
from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate

META = {
    "id": "preholiday_short_hedge_cover",
    "family": "seasonality",
    "mechanism": "Short speculators and temporary equity hedgers may buy back exposure "
    "as liquidity providers reduce capacity before exchange holidays. Buy during the "
    "three weekdays preceding selected closures; this predicts covering demand, not "
    "the rejected Friday long-inventory sale.",
    "source": "Original covering interpretation of pre-holiday returns; Ariel (1990), "
    "High Stock Returns before Holidays. NYSE holiday conventions: "
    "https://www.nyse.com/markets/hours-calendars. MLK, Presidents, Memorial, Labor, "
    "and Thanksgiving only; no early-close sessions are required.",
    "params": {"stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    i = 119
    if len(bars) <= i:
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
        for _ in range(3):
            cursor -= timedelta(days=1)
            while cursor.weekday() >= 5:
                cursor -= timedelta(days=1)
            if day == cursor:
                return [Candidate(i, 1, p["stop"], p["target"])]
    return []
