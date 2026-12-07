"""Month-end pension rebalancing pressure between stocks and bonds."""

import numpy as np
import pandas as pd
from pandas.tseries.offsets import MonthEnd

META = {
    "id": "rv_month_end_rebalance",
    "family": "flow",
    "dataset": "etf_1d",
    "mechanism": "Balanced funds and pensions rebalance to fixed stock/bond weights on a "
    "calendar; after stocks outperform bonds month-to-date they must sell stocks and buy bonds "
    "near month end (and vice versa). This predictable, price-insensitive flow depresses the "
    "winner relative to the loser in the last days of the month; front-running it is paid by "
    "the rebalancers.",
    "source": "Harvey, Mazzoleni & Melone 2025, The Unintended Consequences of Rebalancing "
    "(NBER w33554)",
    "params": {"days": 5},
}


def weights(panel, days):
    close = panel.close[["SPY", "TLT"]]
    idx = close.index
    dates = idx.tz_localize(None).normalize()
    month_end = dates + MonthEnd(0)
    # Business days strictly after t up to and including month end: a pure calendar function.
    left = np.busday_count((dates + pd.Timedelta(days=1)).values.astype("datetime64[D]"),
                           (month_end + pd.Timedelta(days=1)).values.astype("datetime64[D]"))
    in_window = pd.Series((left >= 1) & (left <= days), index=idx)
    lr = np.log(close).diff()
    vol = lr.rolling(63, min_periods=63).std()
    rel = lr["SPY"] / vol["SPY"] - lr["TLT"] / vol["TLT"]  # risk-balanced stocks minus bonds
    month = pd.Series(dates.to_period("M"), index=idx)
    mtd = rel.groupby(month).cumsum()
    side = -np.sign(mtd).where(in_window, 0.0).fillna(0.0)  # short the month-to-date winner
    inv = 1 / vol
    share = inv.div(inv.sum(axis=1), axis=0)
    out = pd.DataFrame(0.0, index=idx, columns=panel.close.columns)
    out["SPY"] = (side * share["SPY"]).fillna(0.0)
    out["TLT"] = (-side * share["TLT"]).fillna(0.0)
    return out
