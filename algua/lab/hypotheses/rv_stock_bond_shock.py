"""Reversal of extreme short-horizon stock-vs-bond relative moves."""

import numpy as np
import pandas as pd

META = {
    "id": "rv_stock_bond_shock",
    "family": "reversal",
    "dataset": "etf_1d",
    "mechanism": "Extreme multi-day swings between stocks and Treasuries are amplified by "
    "flight-to-quality and de-leveraging flows that must trade regardless of price; once the "
    "forced flow is done the relative move partly reverts. Risk-balanced long/short between "
    "SPY and TLT isolates the relative overshoot from the equity premium.",
    "source": "Original, motivated by Nagel 2012 (liquidity provision earns most in stress) and "
    "flight-to-quality literature (Baele, Bekaert, Inghelbrecht & Wei 2020, RFS)",
    "params": {"lookback": 3, "threshold": 2.0, "hold": 5},
}


def weights(panel, lookback, threshold, hold):
    r = panel.close[["SPY", "TLT"]].pct_change(fill_method=None)
    vol = r.rolling(63, min_periods=63).std()
    spread = r["SPY"] / vol["SPY"] - r["TLT"] / vol["TLT"]  # risk-balanced stock minus bond
    move = spread.rolling(lookback, min_periods=lookback).sum()
    sd = move.rolling(252, min_periods=252).std()
    z = move / sd
    trigger = (-np.sign(z)).where(z.abs() > threshold, 0.0).fillna(0.0)
    held = trigger.rolling(hold, min_periods=1).sum().clip(-1, 1)  # full size for `hold` bars
    inv = 1 / vol
    share = inv.div(inv.sum(axis=1), axis=0)  # risk-parity split of gross 1
    out = pd.DataFrame(0.0, index=r.index, columns=panel.close.columns)
    out["SPY"] = (held * share["SPY"]).fillna(0.0)
    out["TLT"] = (-held * share["TLT"]).fillna(0.0)
    return out
