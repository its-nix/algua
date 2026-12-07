"""Test broad equity buying pressure in monthly equity-option expiry week."""

import exchange_calendars as xcals
import pandas as pd

META = {
    "id": "cal_option_expiry",
    "family": "flow",
    "dataset": "etf_1d",
    "mechanism": "Options dealers covering short stock hedges as monthly contracts expire pay "
    "equity holders. The recurring expiry and hedge unwind can concentrate demand in that week.",
    "source": "Stivers & Sun (2013), Returns and option activity over the option-expiration week",
    "params": {"holding_sessions": 5},
}


def weights(panel, holding_sessions):
    day = pd.offsets.CustomBusinessDay(calendar=xcals.get_calendar("XNYS").regular_holidays)
    sessions = pd.date_range("1994-01-01", "2027-01-31", freq=day, tz="UTC")
    third_fridays = pd.date_range(
        "1994-01-01", "2027-01-31", freq=pd.offsets.WeekOfMonth(week=2, weekday=4), tz="UTC"
    )
    expiry = pd.DatetimeIndex([day.rollback(friday) for friday in third_fridays])
    # Count trading sessions backward from expiry, including expiry.
    target = pd.DatetimeIndex([
        session
        for end in expiry
        for session in sessions[sessions <= end][-holding_sessions:]
    ])
    active = pd.Series(sessions.isin(target), index=sessions).shift(1, fill_value=False)
    return active.reindex(panel.close.index, fill_value=False).astype(float).to_frame("SPY")
