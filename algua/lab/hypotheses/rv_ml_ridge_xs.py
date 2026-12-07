"""Cross-sectional ridge ranking model on lagged multi-horizon returns (ML)."""

import numpy as np
import pandas as pd

META = {
    "id": "rv_ml_ridge_xs",
    "family": "ml",
    "dataset": "etf_1d",
    "mechanism": "Cross-asset ETFs mix short-term reversal (liquidity provision) and "
    "medium-term momentum (slow-moving capital); a regularised linear model fitted on an "
    "expanding window learns the net predictive sign of each horizon jointly instead of by "
    "hand. The long/short book is paid by whichever of these two flow-driven premia the data "
    "support, net of their overlap.",
    "source": "Gu, Kelly & Xiu 2020, Empirical asset pricing via machine learning (RFS); "
    "features from Jegadeesh 1990 and Jegadeesh & Titman 1993",
    "params": {"horizon": 5, "ridge": 1.0},
}

HORIZONS = (1, 5, 21, 63, 252)
MIN_DOLLAR_VOLUME = 5e6
MIN_NAMES = 10
MIN_TRAIN_DATES = 504  # two years of labelled dates before the first fit


def _xs_rank(df):
    return df.rank(axis=1, pct=True).sub(0.5)


def weights(panel, horizon, ridge):
    close = panel.close
    r = close.pct_change(fill_method=None)
    vol = r.rolling(63, min_periods=63).std()
    dv = (close * panel.volume).rolling(63, min_periods=63).median()
    elig = (dv >= MIN_DOLLAR_VOLUME) & close.shift(252).notna() & vol.notna()
    feats = []
    for h in HORIZONS:
        f = (close / close.shift(h) - 1) / (vol * np.sqrt(h))
        feats.append(_xs_rank(f.where(elig)))
    # Label for date d uses closes d+1..d+horizon; it is only used once d+horizon <= fit date.
    fwd = (close.shift(-horizon) / close - 1) / (vol * np.sqrt(horizon))
    fwd = fwd.where(elig)
    label = fwd.sub(fwd.mean(axis=1), axis=0)
    T, N, K = len(close), close.shape[1], len(HORIZONS)
    Xall = np.stack([f.to_numpy() for f in feats], axis=2)  # T x N x K
    yall = label.to_numpy()
    good = ~np.isnan(Xall).any(axis=2) & ~np.isnan(yall)
    xtx = np.zeros((T, K, K))
    xty = np.zeros((T, K))
    for d in range(T):
        g = good[d]
        if g.sum() >= MIN_NAMES:
            Xd, yd = Xall[d, g], yall[d, g]
            xtx[d], xty[d] = Xd.T @ Xd, Xd.T @ yd
    cum_xtx, cum_xty = np.cumsum(xtx, axis=0), np.cumsum(xty, axis=0)
    n_dates = np.cumsum(good.sum(axis=1) >= MIN_NAMES)
    months = close.index.tz_localize(None).to_period("M")
    coef = None
    pred = np.zeros((T, N))
    for t in range(1, T):
        last = t - horizon  # newest labelled date whose label is fully observed by close t
        if months[t] != months[t - 1] and last >= 0 and n_dates[last] >= MIN_TRAIN_DATES:
            A = cum_xtx[last] + ridge * n_dates[last] * np.eye(K) / 100
            coef = np.linalg.solve(A, cum_xty[last])
        if coef is None:
            continue
        x = Xall[t]
        ok = ~np.isnan(x).any(axis=1)
        if ok.sum() < MIN_NAMES:
            continue
        p = x[ok] @ coef
        p = p - p.mean()
        if np.abs(p).sum() > 0:
            pred[t, ok] = p / np.abs(p).sum()
    w = pd.DataFrame(pred, index=close.index, columns=close.columns)
    return w.rolling(horizon, min_periods=1).mean()
