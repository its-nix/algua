"""Test Ariel's pre-holiday premium from the open to the close before a scheduled closure."""

import exchange_calendars as xcals
import pandas as pd

META = {
    "id": "cal_preholiday",
    "family": "event",
    "dataset": "etf_1d",
    "mode": "intraday",
    "mechanism": "Short sellers buying back exposure ahead of a holiday closure pay investors "
    "who supply shares during the shortened risk-management window. Closure risk recurs.",
    "source": "Ariel (1990), High Stock Returns before Holidays",
    "params": {"risk_window": 21},
}


def weights(panel, risk_window):
    calendar = xcals.get_calendar("XNYS").regular_holidays
    day = pd.offsets.CustomBusinessDay(calendar=calendar)
    holidays = calendar.holidays("1994-01-01", "2026-12-31")
    # A weekday exchange holiday follows the target session. Decide one session earlier.
    decisions = pd.DatetimeIndex([holiday - 2 * day for holiday in holidays]).tz_localize("UTC")
    active = panel.close.index.isin(decisions)
    intraday = panel.close["SPY"] / panel.open["SPY"] - 1
    # One trading month estimates volatility. Budget 1% daily risk, with no leverage.
    size = (0.01 / intraday.rolling(risk_window).std()).clip(upper=1)
    return size.where(active, 0).to_frame("SPY")
