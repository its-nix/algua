"""Equity timing on the VIX term structure: hold SPY in contango, step aside in backwardation."""

import pandas as pd

META = {
    "id": "macro_vix_term_structure",
    "family": "volatility",
    "dataset": "etf_1d",
    "mechanism": "In contango (VIX below VIX3M) option sellers earn a stable variance premium and "
    "equities drift up; backwardation marks acute stress when hedgers pay up and the equity "
    "premium is negative in the short run. Investors who must hedge in panics pay you.",
    "source": "Simon & Campasano 2014 (J. Derivatives), The VIX futures basis; Fassas & "
    "Hourvouliades 2019 (term structure as a predictor)",
    # Threshold fixed at 1.0 (contango/backwardation boundary) from first principles.
    "params": {"smooth": 5},
}


def weights(panel, smooth):
    idx = panel.extra["index"]
    # ^VIX / ^VIX3M close at 16:15 ET, after the 16:00 ETF close: use them one bar later.
    ratio = (idx["^VIX"] / idx["^VIX3M"]).shift(1).rolling(smooth).mean()
    w = pd.DataFrame(0.0, index=panel.close.index, columns=panel.close.columns)
    w["SPY"] = (ratio < 1.0).astype(float).where(ratio.notna(), 0.0)
    return w
