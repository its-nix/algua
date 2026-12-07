"""Month-end target-weight rebalancing; morning return is an imperfect pressure proxy."""

from calendar import monthrange
from datetime import timedelta
from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "month_end_balance_sheet_reversion",
    "family": "event",
    "mechanism": "Target-weight allocators trading near month-end may sell intraday equity "
    "outperformance and buy underperformance to restore weights. Their benchmark-driven "
    "afternoon demand could reverse the morning move in the final two calendar weekdays.",
    "source": "Original; deterministic Gregorian month-end window, not a holiday-adjusted "
    "exchange calendar or an observed institutional imbalance",
    "params": {"move_min": 8, "stop": 40, "target": 64},
}


def rule(bars, ctx, p):
    i = 269  # 13:00 CT: observe morning, participate before the close auction.
    if len(bars) <= i:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    remaining = monthrange(day.year, day.month)[1] - day.day
    weekdays_left = sum(
        (day + timedelta(days=k)).weekday() < 5 for k in range(1, remaining + 1)
    )
    if day.weekday() >= 5 or weekdays_left > 1:
        return []
    move = _t(bars[i].close) - _t(bars[0].open)
    if abs(move) < p["move_min"] or move == 0:
        return []
    return [Candidate(i, -1 if move > 0 else 1, p["stop"], p["target"])]
