"""A fixed midmonth payroll-contribution window, not a month-start subscription rule."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate

META = {
    "id": "semimonth_retirement_allocation",
    "family": "seasonality",
    "mechanism": "Retirement administrators investing semimonthly payroll deductions "
    "may create inelastic equity demand shortly after midmonth paydays. Buy ahead of "
    "the remaining cash-day allocation, with contributing households as the proposed "
    "liquidity takers. This is post-payday demand, not pre-deadline tax cash supply.",
    "source": "original; calendar days 16-18 are a preregistered payroll-flow proxy, "
    "not an asserted statutory contribution deadline or observed fund-flow schedule",
    "params": {"stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    i = 59
    if len(bars) <= i:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    if day.weekday() >= 5 or not 16 <= day.day <= 18:
        return []
    return [Candidate(i, 1, p["stop"], p["target"])]
