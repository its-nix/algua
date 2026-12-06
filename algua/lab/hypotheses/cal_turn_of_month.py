"""Buy US equities on the last session and the first three sessions of each month."""

import exchange_calendars as xcals
import pandas as pd

META = {
    "id": "cal_turn_of_month",
    "family": "flow",
    "dataset": "etf_1d",
    "mechanism": "Institutions raise cash ahead of recurring month-end payments, conceding price "
    "to buyers who hold through the turn while the selling pressure dissipates.",
    "source": "Lakonishok & Smidt (1988), Are Seasonal Anomalies Real?; "
    "Etula et al., Dash for Cash",
    "params": {"first_sessions": 3},
}


def weights(panel, first_sessions):
    # Use recurring exchange holidays. Unscheduled closures cannot inform earlier decisions.
    day = pd.offsets.CustomBusinessDay(calendar=xcals.get_calendar("XNYS").regular_holidays)
    sessions = pd.date_range("1994-01-01", "2027-01-31", freq=day, tz="UTC")
    month = pd.Series(sessions.month, index=sessions)
    offset = month.groupby(sessions.tz_localize(None).to_period("M")).cumcount()
    is_last = month.ne(month.shift(-1))
    active = (is_last | (offset < first_sessions)).shift(1, fill_value=False)
    return active.reindex(panel.close.index, fill_value=False).astype(float).to_frame("SPY")
