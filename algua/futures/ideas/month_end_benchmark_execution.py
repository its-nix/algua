"""Follow late benchmark execution, not a morning return or target-weight fade."""

from calendar import monthrange
from datetime import timedelta
from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "month_end_benchmark_execution",
    "family": "event",
    "mechanism": "Month-end benchmark trackers split close-linked orders through the late "
    "afternoon. Follow the first late execution wave in the last two weekdays; managers "
    "minimizing benchmark tracking error may pay continued price impact.",
    "source": "Original; deterministic Gregorian final-two-weekday window. Not an exchange "
    "holiday calendar or observed closing-auction imbalance.",
    "params": {"stop": 32, "target": 64},
}


def rule(bars, ctx, p):
    if len(bars) <= 344:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    left = monthrange(day.year, day.month)[1] - day.day
    weekdays = sum((day + timedelta(days=k)).weekday() < 5 for k in range(1, left + 1))
    if day.weekday() >= 5 or weekdays > 1:
        return []
    # 14:00-14:15 CT, not the cash-open-to-afternoon move.
    move = _t(bars[344].close) - _t(bars[330].open)
    if not move:
        return []
    return [Candidate(344, 1 if move > 0 else -1, p["stop"], p["target"])]
