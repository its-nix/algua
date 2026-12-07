"""Hold US equity risk in the November–April half of the year."""

import exchange_calendars as xcals
import pandas as pd

META = {
    "id": "cal_halloween",
    "family": "seasonality",
    "dataset": "etf_1d",
    "mechanism": "Investor participation and buying demand recover after recurring summer "
    "vacations. Investors returning to the market bid up shares carried through winter.",
    "source": "Bouman & Jacobsen (2002), The Halloween Indicator, Sell in May and Go Away",
    "params": {"risk_window": 63},
}


def weights(panel, risk_window):
    day = pd.offsets.CustomBusinessDay(calendar=xcals.get_calendar("XNYS").regular_holidays)
    sessions = pd.date_range("1994-01-01", "2027-01-31", freq=day, tz="UTC")
    winter = pd.Series((sessions.month >= 11) | (sessions.month <= 4), index=sessions)
    active = winter.shift(1, fill_value=False).reindex(panel.close.index, fill_value=False)
    daily = panel.close["SPY"].pct_change(fill_method=None)
    # A quarter estimates the regime's daily risk. Budget 10% annual volatility without leverage.
    size = (0.10 / (252 ** 0.5 * daily.rolling(risk_window).std())).clip(upper=1)
    return size.where(active, 0).to_frame("SPY")
