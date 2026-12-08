"""Futures time-series momentum, 12 months (preregistered 2026-12-08, before the panel existed)."""

import numpy as np

META = {
    "id": "fut_tsmom_12m",
    "family": "trend",
    "dataset": "futures_1d",
    "mechanism": "Slow-moving capital and hedging demand make 12-month futures returns persist; "
    "hedgers and late trend-followers pay. Inverse-vol weights equalise each market's risk.",
    "source": "Moskowitz, Ooi & Pedersen 2012, Time series momentum (JFE)",
    "params": {"lookback": 252, "vol_window": 60},
}


def weights(panel, lookback, vol_window):
    close = panel.close
    signal = np.sign(close / close.shift(lookback) - 1)
    inv_vol = 1 / close.pct_change(fill_method=None).rolling(vol_window).std()
    inv_vol = inv_vol.where(signal.notna())
    return signal * inv_vol.div(inv_vol.sum(axis=1), axis=0)
