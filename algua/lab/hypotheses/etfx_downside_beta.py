"""Relative downside beta across equity ETFs: crash-sensitive assets should earn a premium."""

import numpy as np
import pandas as pd

META = {
    "id": "etfx_downside_beta",
    "family": "other",
    "dataset": "etf_1d",
    "mechanism": "Loss-averse investors dislike assets that fall more with the market in down "
    "markets than their ordinary beta implies, so assets with high downside beta relative to "
    "regular beta must offer a higher expected return. Long high relative-downside-beta, short "
    "low, harvests that crash-risk premium. Paid by investors buying downside protection via "
    "defensive assets.",
    "source": "Ang, Chen & Xing 2006, Downside Risk (RFS); Lettau, Maggiori & Weber 2014 "
    "(downside risk across asset classes, JFE)",
    "params": {"window": 252},
}

EQUITY = (
    "QQQ IWM DIA MDY IWD IWF IWN IWO XLB XLE XLF XLI XLK XLP XLU XLV XLY XLRE XLC "
    "EFA EEM EWJ EWG EWU EWC EWA EWZ EWH EWT EWY FXI EWW EWS EWP EWI EWQ EWL EWN EWD INDA "
    "VNQ IYR"
).split()
FRAC = 1 / 3


def _monthly(w: pd.DataFrame) -> pd.DataFrame:
    month = pd.Series(w.index.year * 12 + w.index.month, index=w.index)
    first = (month.diff() != 0).to_numpy()
    return w.fillna(0.0)[first].reindex(w.index).ffill()


def _beta(ri: pd.DataFrame, rm: pd.Series, window: int) -> pd.DataFrame:
    mp = window // 2
    cov = ri.rolling(window, min_periods=mp).cov(rm)
    return cov.div(rm.rolling(window, min_periods=mp).var(), axis=0)


def weights(panel, window):
    close = panel.close
    cols = [c for c in EQUITY if c in close.columns]
    # 3-day returns soften non-synchronous closes of country ETFs.
    r = np.log(close).diff(3)
    rm = r["SPY"]
    beta = _beta(r[cols], rm, window)
    down = rm < rm.rolling(window, min_periods=window // 2).mean().shift(1)  # ACX: below mean
    rm_d = rm.where(down)
    ri_d = r[cols].where(down, axis=0)
    # Downside beta over the down days inside the trailing window (rolling skips NaN days).
    cov_d = ri_d.rolling(window, min_periods=window // 4).cov(rm_d)
    beta_d = cov_d.div(rm_d.rolling(window, min_periods=window // 4).var(), axis=0)
    score = beta_d - beta  # relative downside beta
    n = score.notna().sum(axis=1)
    pct = score.rank(axis=1, pct=True)
    long = (pct > 1 - FRAC).astype(float).where(score.notna(), 0.0)
    short = (pct <= FRAC).astype(float).where(score.notna(), 0.0)
    long = long.div(long.sum(axis=1).where(lambda x: x > 0), axis=0)
    short = short.div(short.sum(axis=1).where(lambda x: x > 0), axis=0)
    w = (0.5 * (long - short)).where(n >= 10, 0.0).fillna(0.0)
    return _monthly(w.reindex(columns=close.columns, fill_value=0.0))
