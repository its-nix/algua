"""Test whether Friday-to-Monday gaps price adverse news deferred over the weekend."""

import exchange_calendars as xcals
import pandas as pd

META = {
    "id": "cal_weekend_bad_news",
    "family": "event",
    "dataset": "etf_1d",
    "mode": "overnight",
    "mechanism": "Companies can defer adverse announcements until late Friday to reduce "
    "attention. Investors holding through the weekend absorb the resulting markdown at reopening.",
    "source": "French (1980), Stock returns and the weekend effect; ETF overnight extension",
    "params": {"risk_window": 21},
}


def weights(panel, risk_window):
    calendar = xcals.get_calendar("XNYS").regular_holidays
    holidays = calendar.holidays("1994-01-01", "2026-12-31").tz_localize("UTC")
    index = panel.close.index
    regular_weekend = (index.dayofweek == 4) & ~(index + pd.Timedelta(days=3)).isin(holidays)
    gaps = panel.open["SPY"] / panel.close["SPY"].shift(1) - 1
    # One trading month of gaps sets the position size for a 1% risk budget.
    size = (0.01 / gaps.rolling(risk_window).std()).clip(upper=1)
    return (-size).where(regular_weekend, 0).to_frame("SPY")
