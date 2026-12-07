"""Two-sided late price impact as holiday liquidity capacity retreats."""

from datetime import date, timedelta
from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "preholiday_quote_capacity_escape",
    "family": "seasonality",
    "mechanism": "Before scheduled holidays, reduced dealer staffing and risk capacity may "
    "leave remaining customer orders with persistent impact. Follow the early-afternoon "
    "displacement in either direction, rather than assuming short hedges must be bought back.",
    "source": "Original capacity hypothesis; NYSE recurring holiday conventions at "
    "https://www.nyse.com/markets/hours-calendars (MLK, Presidents, Memorial, Labor, "
    "Thanksgiving). Four preceding weekdays; no future session availability is consulted.",
    "params": {"move_min": 8, "stop": 40, "target": 80},
}


def rule(bars, ctx, p):
    i = 269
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
    eligible = False
    for holiday in holidays:
        cursor = holiday
        for _ in range(4):
            cursor -= timedelta(days=1)
            while cursor.weekday() >= 5:
                cursor -= timedelta(days=1)
            eligible = eligible or day == cursor
    if not eligible:
        return []
    move = _t(bars[i].close) - _t(bars[210].open)
    if abs(move) < p["move_min"] or move == 0:
        return []
    return [Candidate(i, 1 if move > 0 else -1, p["stop"], p["target"])]
