"""Index short-term reversal only when the move is broad (low sector dispersion)."""

import numpy as np
import pandas as pd

META = {
    "id": "rv_dispersion_reversal",
    "family": "reversal",
    "dataset": "etf_1d",
    "mechanism": "An index move that every sector shares (low cross-sector dispersion) is more "
    "likely a market-wide liquidity or de-risking shock than sector-specific news; such "
    "non-informational moves revert, while high-dispersion moves reflect information and do "
    "not. Fading the index only in low-dispersion regimes is paid by forced, price-insensitive "
    "sellers and buyers.",
    "source": "Original, motivated by Nagel 2012 (liquidity provision) and Campbell, Grossman "
    "& Wang 1993 (volume-related return reversals)",
    "params": {"lookback": 5, "disp_window": 252, "disp_pct": 0.5},
}

SECTORS = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]


def weights(panel, lookback, disp_window, disp_pct):
    c = panel.close
    r = c.pct_change(fill_method=None)
    sec = (c[SECTORS] / c[SECTORS].shift(lookback) - 1)
    disp = sec.std(axis=1).where(sec.notna().sum(axis=1) == len(SECTORS))
    rank = disp.rolling(disp_window, min_periods=disp_window).rank(pct=True)
    vol = r["SPY"].rolling(63, min_periods=63).std() * np.sqrt(lookback)
    z = (c["SPY"] / c["SPY"].shift(lookback) - 1) / vol
    pos = (-z).clip(-1, 1).where(rank <= disp_pct, 0.0).fillna(0.0)
    out = pd.DataFrame(0.0, index=c.index, columns=c.columns)
    out["SPY"] = pos
    return out
