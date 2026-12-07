"""Buy the scheduled FOMC close-to-open window before the policy release."""

import exchange_calendars as xcals
import pandas as pd

META = {
    "id": "cal_pre_fomc",
    "family": "event",
    "dataset": "etf_1d",
    "mode": "overnight",
    "mechanism": "Uncertainty-averse investors discount equities before scheduled Fed decisions. "
    "Investors willing to carry overnight risk may collect part of the premium as policy "
    "uncertainty falls ahead of the release.",
    "source": "Lucca & Moench (2015), The Pre-FOMC Announcement Drift; Ai & Bansal (2018)",
    "params": {"risk_window": 21},
}

# Scheduled decision days from the Federal Reserve's annual meeting records and calendar.
# https://www.federalreserve.gov/monetarypolicy/fomc_historical.htm (1995–2020)
# https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm (2021–2026)
# Lucca & Moench, Table B.1, cross-checks the historical announcement dates.
# March 18, 2020 was canceled before the entry at the preceding close.
SCHEDULE = {
    1995: "02-01 03-28 05-23 07-06 08-22 09-26 11-15 12-19",
    1996: "01-31 03-26 05-21 07-03 08-20 09-24 11-13 12-17",
    1997: "02-05 03-25 05-20 07-02 08-19 09-30 11-12 12-16",
    1998: "02-04 03-31 05-19 07-01 08-18 09-29 11-17 12-22",
    1999: "02-03 03-30 05-18 06-30 08-24 10-05 11-16 12-21",
    2000: "02-02 03-21 05-16 06-28 08-22 10-03 11-15 12-19",
    2001: "01-31 03-20 05-15 06-27 08-21 10-02 11-06 12-11",
    2002: "01-30 03-19 05-07 06-26 08-13 09-24 11-06 12-10",
    2003: "01-29 03-18 05-06 06-25 08-12 09-16 10-28 12-09",
    2004: "01-28 03-16 05-04 06-30 08-10 09-21 11-10 12-14",
    2005: "02-02 03-22 05-03 06-30 08-09 09-20 11-01 12-13",
    2006: "01-31 03-28 05-10 06-29 08-08 09-20 10-25 12-12",
    2007: "01-31 03-21 05-09 06-28 08-07 09-18 10-31 12-11",
    2008: "01-30 03-18 04-30 06-25 08-05 09-16 10-29 12-16",
    2009: "01-28 03-18 04-29 06-24 08-12 09-23 11-04 12-16",
    2010: "01-27 03-16 04-28 06-23 08-10 09-21 11-03 12-14",
    2011: "01-26 03-15 04-27 06-22 08-09 09-21 11-02 12-13",
    2012: "01-25 03-13 04-25 06-20 08-01 09-13 10-24 12-12",
    2013: "01-30 03-20 05-01 06-19 07-31 09-18 10-30 12-18",
    2014: "01-29 03-19 04-30 06-18 07-30 09-17 10-29 12-17",
    2015: "01-28 03-18 04-29 06-17 07-29 09-17 10-28 12-16",
    2016: "01-27 03-16 04-27 06-15 07-27 09-21 11-02 12-14",
    2017: "02-01 03-15 05-03 06-14 07-26 09-20 11-01 12-13",
    2018: "01-31 03-21 05-02 06-13 08-01 09-26 11-08 12-19",
    2019: "01-30 03-20 05-01 06-19 07-31 09-18 10-30 12-11",
    2020: "01-29 04-29 06-10 07-29 09-16 11-05 12-16",
    2021: "01-27 03-17 04-28 06-16 07-28 09-22 11-03 12-15",
    2022: "01-26 03-16 05-04 06-15 07-27 09-21 11-02 12-14",
    2023: "02-01 03-22 05-03 06-14 07-26 09-20 11-01 12-13",
    2024: "01-31 03-20 05-01 06-12 07-31 09-18 11-07 12-18",
    2025: "01-29 03-19 05-07 06-18 07-30 09-17 10-29 12-10",
    2026: "01-28 03-18 04-29 06-17 07-29 09-16 10-28 12-09",
}


def weights(panel, risk_window):
    day = pd.offsets.CustomBusinessDay(calendar=xcals.get_calendar("XNYS").regular_holidays)
    announcements = pd.DatetimeIndex([
        f"{year}-{month_day}" for year, dates in SCHEDULE.items() for month_day in dates.split()
    ], tz="UTC")
    decisions = pd.DatetimeIndex([date - day for date in announcements])
    # The next open is before the announcement. Daily bars omit the post-open pre-release drift.
    overnight = panel.open["SPY"] / panel.close["SPY"].shift(1) - 1
    size = (0.01 / overnight.rolling(risk_window).std()).clip(upper=1)
    return size.where(panel.close.index.isin(decisions), 0).to_frame("SPY")
