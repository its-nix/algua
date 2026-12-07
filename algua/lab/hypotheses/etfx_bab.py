"""Betting against beta across equity ETFs (US styles, sectors, countries, REITs)."""

import numpy as np
import pandas as pd

META = {
    "id": "etfx_bab",
    "family": "volatility",
    "dataset": "etf_1d",
    "mechanism": "Leverage-constrained investors who want more risk overweight high-beta assets "
    "instead of levering, bidding them up; low-beta assets therefore earn more per unit of beta. "
    "A beta-neutral book long levered low-beta, short de-levered high-beta collects that. Paid by "
    "leverage-constrained/benchmarked investors; persists because the constraint is structural.",
    "source": "Frazzini & Pedersen 2014, Betting Against Beta (JFE); Black 1972",
    "params": {"corr_window": 756, "vol_window": 252},
}

EQUITY = (
    "QQQ IWM DIA MDY IWD IWF IWN IWO XLB XLE XLF XLI XLK XLP XLU XLV XLY XLRE XLC "
    "EFA EEM EWJ EWG EWU EWC EWA EWZ EWH EWT EWY FXI EWW EWS EWP EWI EWQ EWL EWN EWD INDA "
    "VNQ IYR"
).split()
SHRINK = 0.6  # Frazzini-Pedersen Vasicek shrinkage towards 1


def _monthly(w: pd.DataFrame) -> pd.DataFrame:
    month = pd.Series(w.index.year * 12 + w.index.month, index=w.index)
    first = (month.diff() != 0).to_numpy()
    return w.fillna(0.0)[first].reindex(w.index).ffill()


def weights(panel, corr_window, vol_window):
    close = panel.close
    cols = [c for c in EQUITY if c in close.columns]
    logp = np.log(close)
    r1 = logp.diff()
    r3 = logp.diff(3)  # overlapping 3-day returns soften non-synchronous country closes
    m1, m3 = r1["SPY"], r3["SPY"]
    corr = r3[cols].rolling(corr_window, min_periods=corr_window // 2).corr(m3)
    sd_i = r1[cols].rolling(vol_window, min_periods=vol_window // 2).std()
    sd_m = m1.rolling(vol_window, min_periods=vol_window // 2).std()
    beta = SHRINK * corr.mul(sd_i).div(sd_m, axis=0) + (1 - SHRINK)
    beta = beta.where(beta > 0.1)  # guard the 1/beta leverage
    n = beta.notna().sum(axis=1)
    rank = beta.rank(axis=1)
    centred = rank.sub(rank.mean(axis=1), axis=0)
    low = (-centred).clip(lower=0)
    high = centred.clip(lower=0)
    low = low.div(low.sum(axis=1).where(lambda x: x > 0), axis=0)
    high = high.div(high.sum(axis=1).where(lambda x: x > 0), axis=0)
    beta_low = (low * beta).sum(axis=1, min_count=1)
    beta_high = (high * beta).sum(axis=1, min_count=1)
    w = low.div(beta_low, axis=0) - high.div(beta_high, axis=0)  # ex-ante beta neutral
    w = w.where(n >= 10, 0.0).fillna(0.0)
    gross = w.abs().sum(axis=1)
    out = w.div(gross.where(gross > 0), axis=0).fillna(0.0)
    return _monthly(out.reindex(columns=close.columns, fill_value=0.0))
