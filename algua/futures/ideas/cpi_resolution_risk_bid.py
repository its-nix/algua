"""Post-release risk-budget restoration, without estimating the CPI surprise."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate

META = {
    "id": "cpi_resolution_risk_bid",
    "family": "event",
    "mechanism": "Investors who cut equity exposure ahead of inflation uncertainty may rebuild "
    "it after the release. Buy after the opening auction irrespective of price direction; "
    "returning risk buyers, rather than a forecast inflation surprise, would pay the desk.",
    "source": "Original; BLS CPI release calendars, "
    "https://www.bls.gov/schedule/news_release/cpi.htm; 2019-2024 dates only",
    "params": {"stop": 48, "target": 96},
}

# Release day by calendar month, not reference month. Unknown years abstain.
_DAYS = {
    2019: (11, 13, 12, 10, 10, 12, 11, 13, 12, 10, 13, 11),
    2020: (14, 13, 11, 10, 12, 10, 14, 12, 11, 13, 12, 10),
    2021: (13, 10, 10, 13, 12, 10, 13, 11, 14, 13, 10, 10),
    2022: (12, 10, 10, 12, 11, 10, 13, 10, 13, 13, 10, 13),
    2023: (12, 14, 14, 12, 10, 13, 12, 10, 13, 12, 14, 12),
    2024: (11, 13, 12, 10, 15, 12, 11, 14, 11, 10, 13, 11),
}


def rule(bars, ctx, p):
    if len(bars) <= 29:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    dates = _DAYS.get(day.year)
    if dates is None or day.day != dates[day.month - 1]:
        return []
    return [Candidate(29, 1, p["stop"], p["target"])]
