"""Futures trend, equal blend of 1-, 3- and 12-month signals (preregistered 2026-12-08)."""

import numpy as np

META = {
    "id": "fut_trend_1_3_12",
    "family": "trend",
    "dataset": "futures_1d",
    "mechanism": "Under-reaction then over-reaction to news makes futures trend at 1-12 months; "
    "blending horizons reacts faster at turns. Hedgers and slow allocators pay.",
    "source": "Hurst, Ooi & Pedersen 2017, A Century of Evidence on Trend-Following Investing",
    "params": {"short": 21, "mid": 63, "long": 252, "vol_window": 60},
}


def weights(panel, short, mid, long, vol_window):
    close = panel.close
    signs = [np.sign(close / close.shift(n) - 1) for n in (short, mid, long)]
    signal = (signs[0] + signs[1] + signs[2]) / 3  # NaN until the 12-month signal exists
    inv_vol = 1 / close.pct_change(fill_method=None).rolling(vol_window).std()
    inv_vol = inv_vol.where(signal.notna())
    return signal * inv_vol.div(inv_vol.sum(axis=1), axis=0)
