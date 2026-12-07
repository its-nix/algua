"""Recurring tax-remittance cash demand, rather than month-end allocation."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate

META = {
    "id": "midmonth_tax_cash_supply",
    "family": "seasonality",
    "mechanism": "Monthly payroll-tax depositors need cash around the fifteenth. Treasury "
    "desks or their asset managers may sell liquid risk inventory ahead of remittance; "
    "short the cash session on calendar dates 12 through 14. Equity-futures transmission "
    "is a conjecture, not an observed tax flow.",
    "source": "Original; IRS Publication 15, monthly schedule depositors generally deposit "
    "by the fifteenth of the following month, https://www.irs.gov/publications/p15. "
    "Fixed pre-deadline calendar window; not a claim to model every holiday extension.",
    "params": {"stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    i = 59
    if len(bars) <= i:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    if day.weekday() >= 5 or not 12 <= day.day <= 14:
        return []
    return [Candidate(i, -1, p["stop"], p["target"])]
