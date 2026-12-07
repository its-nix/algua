"""Unconditional calendar-directed demand, not price-conditioned momentum."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate

META = {
    "id": "month_start_subscription_demand",
    "family": "seasonality",
    "mechanism": "Retirement contributions and fund subscriptions available at a new month "
    "may produce price-insensitive equity purchases across the cash day. Buy alongside that "
    "deployment, testing calendar-specific demand rather than overnight beta or a trend signal.",
    "source": "Original implementation; turn-of-month hypothesis, McConnell and Xu (2008), "
    "Equity Returns at the Turn of the Month; first three calendar weekdays only",
    "params": {"stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    i = 29  # Avoid the opening auction; all parameters set before results.
    if len(bars) <= i:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    weekdays_elapsed = sum(
        (day - timedelta(days=k)).weekday() < 5 for k in range(day.day)
    )
    if day.weekday() >= 5 or weekdays_elapsed > 3:
        return []
    return [Candidate(i, 1, p["stop"], p["target"])]
