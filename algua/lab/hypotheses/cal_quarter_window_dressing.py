"""Fade recent equity winners at the start of a new reporting quarter."""

import exchange_calendars as xcals
import pandas as pd

META = {
    "id": "cal_quarter_window_dressing",
    "family": "flow",
    "dataset": "etf_1d",
    "mechanism": "Active funds make disclosed holdings look better by buying visible winners "
    "before reporting dates. Their temporary price impact pays investors who fade the move "
    "once the reporting deadline has passed.",
    "source": "Brown et al. (2017), Starting on the Wrong Foot: Seasonality in "
    "Mutual Fund Performance",
    "params": {"lookback": 63},
}

SECTORS = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]


def weights(panel, lookback):
    day = pd.offsets.CustomBusinessDay(calendar=xcals.get_calendar("XNYS").regular_holidays)
    sessions = pd.date_range("1994-01-01", "2027-01-31", freq=day, tz="UTC")
    quarter = sessions.tz_localize(None).to_period("Q")
    quarter_ends = sessions[~quarter.duplicated(keep="last")]

    # Three trading months approximate a reporting quarter. Use a fixed ETF universe.
    returns = panel.close[SECTORS].pct_change(lookback, fill_method=None)
    rank = returns.loc[returns.index.isin(quarter_ends)].dropna().rank(
        axis=1, method="average", ascending=False
    )
    centered = rank.sub(rank.mean(axis=1), axis=0)
    return centered.div(centered.abs().sum(axis=1), axis=0)
