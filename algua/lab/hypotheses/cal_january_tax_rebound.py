"""Buy small caps versus large caps when December tax-loss selling subsides."""

import exchange_calendars as xcals
import pandas as pd

META = {
    "id": "cal_january_tax_rebound",
    "family": "flow",
    "dataset": "etf_1d",
    "mechanism": "Taxable investors sell small-cap losers into year-end to realize deductible "
    "losses. Their price concessions pay buyers when the tax deadline passes.",
    "source": "Poterba & Weisbenner (2001), Capital Gains Tax Rules, Tax-Loss Trading, "
    "and Turn-of-the-Year Returns; Keim (1983)",
    "params": {"january_sessions": 5},
}


def weights(panel, january_sessions):
    day = pd.offsets.CustomBusinessDay(calendar=xcals.get_calendar("XNYS").regular_holidays)
    sessions = pd.date_range("1994-01-01", "2027-01-31", freq=day, tz="UTC")
    month = pd.Series(sessions.month, index=sessions)
    offset = month.groupby(sessions.tz_localize(None).to_period("M")).cumcount()
    last_december = month.eq(12) & month.shift(-1).eq(1)
    early_january = month.eq(1) & offset.lt(january_sessions)
    active = (last_december | early_january).shift(1, fill_value=False)
    sleeve = 0.5 * active.reindex(panel.close.index, fill_value=False)
    sleeve = sleeve.where(panel.close[["IWM", "SPY"]].notna().all(axis=1), 0)
    return pd.DataFrame({"IWM": sleeve, "SPY": -sleeve})
