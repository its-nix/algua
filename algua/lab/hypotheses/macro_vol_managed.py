"""Volatility-managed equity: scale SPY by inverse lagged realized variance, monthly."""

import numpy as np
import pandas as pd

META = {
    "id": "macro_vol_managed",
    "family": "volatility",
    "dataset": "etf_1d",
    "mechanism": "Realized variance is persistent but the expected equity return does not rise "
    "one-for-one with it, so the risk-return trade-off is poor right after volatility spikes. "
    "Investors forced to de-risk slowly (or who chase after calm) pay you; cutting exposure when "
    "variance is high raises the Sharpe ratio.",
    "source": "Moreira & Muir 2017 (JF), Volatility-managed portfolios",
    # Gross is capped at 1, so this is the de-levering half of the strategy: w = min(1, c/var).
    "params": {"rv_window": 21, "target_vol": 0.15},
}


def weights(panel, rv_window, target_vol):
    spy = panel.close["SPY"]
    rv = spy.pct_change(fill_method=None).rolling(rv_window).std() * np.sqrt(252)
    raw = ((target_vol / rv) ** 2).clip(upper=1.0)
    month = pd.Series(panel.close.index.to_period("M"), index=panel.close.index)
    first = month != month.shift(1)  # rebalance on the first bar of each month
    w = pd.DataFrame(0.0, index=panel.close.index, columns=panel.close.columns)
    w["SPY"] = raw.where(first).ffill().fillna(0.0)
    return w
