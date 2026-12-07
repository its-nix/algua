"""Hold a Treasury duration tilt into the scheduled month-end index reset."""

import exchange_calendars as xcals
import pandas as pd

META = {
    "id": "cal_treasury_extension",
    "family": "flow",
    "dataset": "etf_1d",
    "mechanism": "Bond index trackers buy duration when old short bonds exit and new longer "
    "bonds enter. They pay holders of duration to meet a recurring tracking deadline.",
    "source": "Bloomberg Barclays Fixed Income Index Methodology (2017), duration extensions",
    "params": {"holding_sessions": 3},
}


def weights(panel, holding_sessions):
    day = pd.offsets.CustomBusinessDay(calendar=xcals.get_calendar("XNYS").regular_holidays)
    sessions = pd.date_range("1994-01-01", "2027-01-31", freq=day, tz="UTC")
    offset = pd.Series(1, index=sessions).groupby(
        sessions.tz_localize(None).to_period("M")
    ).cumcount(ascending=False)
    active = (offset < holding_sessions).shift(1, fill_value=False)
    sleeve = 0.5 * active.reindex(panel.close.index, fill_value=False)
    available = panel.close[["TLT", "SHY"]].notna().all(axis=1)
    sleeve = sleeve.where(available, 0)
    return pd.DataFrame({"TLT": sleeve, "SHY": -sleeve})
