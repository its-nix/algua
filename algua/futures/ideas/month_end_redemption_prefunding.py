"""Cash-raising ahead of a reporting date, not close-benchmark execution."""

from calendar import monthrange
from datetime import timedelta
from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate

META = {
    "id": "month_end_redemption_prefunding",
    "family": "seasonality",
    "mechanism": "Funds provisioning cash for month-end redemptions may sell equities ahead "
    "of the reporting date, transmitting supply through index arbitrage. Short the morning "
    "with two to four weekdays remaining, not the final-day benchmark wave or a return fade.",
    "source": "Original cash-buffer hypothesis; Gregorian weekdays are a coarse planning "
    "window, not an assertion of a particular settlement lag or observed redemption flows.",
    "params": {"stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    i = 59
    if len(bars) <= i:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    remaining = monthrange(day.year, day.month)[1] - day.day
    weekdays_left = sum(
        (day + timedelta(days=k)).weekday() < 5 for k in range(1, remaining + 1)
    )
    if day.weekday() >= 5 or not 2 <= weekdays_left <= 4:
        return []
    return [Candidate(i, -1, p["stop"], p["target"])]
