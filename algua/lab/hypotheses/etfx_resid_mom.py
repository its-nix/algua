"""Residual (market-beta-hedged) momentum across equity ETFs."""

import numpy as np
import pandas as pd

META = {
    "id": "etfx_resid_mom",
    "family": "momentum",
    "dataset": "etf_1d",
    "mechanism": "Under-reaction is to asset-specific news; total-return momentum also loads on "
    "the market and crashes when the market rebounds. Ranking on the idiosyncratic (beta-hedged) "
    "past return, scaled by its own volatility, isolates the under-reaction and should earn a "
    "steadier premium. Paid by investors slow to price local/sector news.",
    "source": "Blitz, Huij & Martens 2011, Residual Momentum (J. Empirical Finance); "
    "Gutierrez & Prinsky 2007",
    "params": {"lookback": 252, "skip": 21},
}

EQUITY = (
    "QQQ IWM DIA MDY IWD IWF IWN IWO XLB XLE XLF XLI XLK XLP XLU XLV XLY XLRE XLC "
    "EFA EEM EWJ EWG EWU EWC EWA EWZ EWH EWT EWY FXI EWW EWS EWP EWI EWQ EWL EWN EWD INDA "
    "VNQ IYR"
).split()
BETA_WINDOW = 756  # 36 months, as in Blitz-Huij-Martens; not a tuned parameter
FRAC = 0.3


def _monthly(w: pd.DataFrame) -> pd.DataFrame:
    month = pd.Series(w.index.year * 12 + w.index.month, index=w.index)
    first = (month.diff() != 0).to_numpy()
    return w.fillna(0.0)[first].reindex(w.index).ffill()


def weights(panel, lookback, skip):
    close = panel.close
    cols = [c for c in EQUITY if c in close.columns]
    logp = np.log(close)
    r3 = logp.diff(3)  # 3-day returns for beta: country ETFs react to US news with a lag
    m3 = r3["SPY"]
    beta = r3[cols].rolling(BETA_WINDOW, min_periods=BETA_WINDOW // 2).cov(m3).div(
        m3.rolling(BETA_WINDOW, min_periods=BETA_WINDOW // 2).var(), axis=0)
    beta = beta.shift(skip)  # estimated before the formation window ends
    # Residual formation return over [t-lookback, t-skip].
    ri = logp[cols].shift(skip) - logp[cols].shift(lookback)
    rm = logp["SPY"].shift(skip) - logp["SPY"].shift(lookback)
    resid = ri - beta.mul(rm, axis=0)
    r1 = logp.diff()
    eps = r1[cols] - beta.mul(r1["SPY"], axis=0)
    resid_vol = eps.shift(skip).rolling(lookback - skip).std() * np.sqrt(lookback - skip)
    score = resid / resid_vol
    n = score.notna().sum(axis=1)
    pct = score.rank(axis=1, pct=True)
    long = (pct > 1 - FRAC).astype(float).where(score.notna(), 0.0)
    short = (pct <= FRAC).astype(float).where(score.notna(), 0.0)
    long = long.div(long.sum(axis=1).where(lambda x: x > 0), axis=0)
    short = short.div(short.sum(axis=1).where(lambda x: x > 0), axis=0)
    w = (0.5 * (long - short)).where(n >= 10, 0.0).fillna(0.0)
    return _monthly(w.reindex(columns=close.columns, fill_value=0.0))
