"""Expanding-window gradient boosting on lagged macro features: next-month SPY / TLT / GLD."""

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor

META = {
    "id": "macro_ml_gbm",
    "family": "ml",
    "dataset": "etf_1d",
    "mechanism": "Same macro state as macro_ml_ridge, but risk premia may depend on interactions "
    "and thresholds (e.g. high VIX matters only in a downtrend, an inverted curve only when "
    "claims rise). Shallow boosted trees refit monthly on strictly past months test whether "
    "non-linear conditioning adds out-of-sample predictability beyond a linear model.",
    "source": "Gu, Kelly & Xiu 2020 (RFS), Empirical asset pricing via machine learning",
    # depth 2 (pairwise interactions), learning rate 0.05, deterministic (no subsampling).
    "params": {"n_estimators": 100, "min_months": 60},
}

ASSETS = ("SPY", "TLT", "GLD")


def _common(panel):
    f, spy = panel.extra["fred"], panel.close["SPY"]
    oil = f["DCOILWTICO"]
    claims = f["ICSA"].rolling(20).mean()
    return pd.DataFrame({
        "slope": f["T10Y3M"],
        "d10y": f["DGS10"] - f["DGS10"].shift(63),
        "logvix": np.log(f["VIXCLS"]),
        "oil": ((oil - oil.shift(63)) / oil.shift(63).abs()).clip(-1, 1),
        "claims": claims / claims.shift(252) - 1,
        "spy_mom": spy / spy.shift(252) - 1,
        "spy_vol": spy.pct_change(fill_method=None).rolling(21).std() * np.sqrt(252),
    })


def weights(panel, n_estimators, min_months):
    c = panel.close
    idx = c.index
    month = pd.Series(idx.to_period("M"), index=idx)
    firsts = np.flatnonzero((month != month.shift(1)).to_numpy())  # refit on month's first bar
    common = _common(panel)
    w = pd.DataFrame(np.nan, index=idx, columns=c.columns)
    w.iloc[firsts] = 0.0
    for asset in ASSETS:
        px = c[asset]
        feats = common.assign(own_mom=px / px.shift(252) - 1, own_1m=px / px.shift(21) - 1)
        X = feats.to_numpy()[firsts]
        p = px.to_numpy()[firsts]
        y = np.full(len(firsts), np.nan)
        y[:-1] = p[1:] / p[:-1] - 1  # y[k] is known at month-start k+1
        col = c.columns.get_loc(asset)
        for m in range(len(firsts)):
            ok = np.isfinite(X[:m]).all(axis=1) & np.isfinite(y[:m])  # labels end at bar m
            if ok.sum() < min_months or not np.isfinite(X[m]).all() or not np.isfinite(p[m]):
                continue
            model = GradientBoostingRegressor(n_estimators=n_estimators, max_depth=2,
                                              learning_rate=0.05, random_state=0)
            model.fit(X[:m][ok], y[:m][ok])
            if model.predict(X[m:m + 1])[0] > 0:
                w.iat[firsts[m], col] = 1.0 / len(ASSETS)
    return w.ffill().fillna(0.0)
