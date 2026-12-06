"""Time-series momentum across asset classes (seed example)."""

import numpy as np

META = {
    "id": "etf_tsmom_12m",
    "family": "trend",
    "dataset": "etf_1d",
    "mechanism": "Slow-moving capital and under-reaction make 12-month returns persist across "
    "asset classes; scaling by volatility equalises risk.",
    "source": "Moskowitz, Ooi & Pedersen 2012, Time series momentum (JFE)",
    "params": {"lookback": 252, "vol_window": 60},
}


def weights(panel, lookback, vol_window):
    close = panel.close
    signal = np.sign(close / close.shift(lookback) - 1)
    vol = close.pct_change(fill_method=None).rolling(vol_window).std()
    raw = signal / vol
    return raw.div(raw.abs().sum(axis=1), axis=0)
