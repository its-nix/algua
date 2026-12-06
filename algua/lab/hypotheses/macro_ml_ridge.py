"""Expanding-window ridge on lagged macro features: next-month SPY / TLT / GLD returns."""

import numpy as np
import pandas as pd

META = {
    "id": "macro_ml_ridge",
    "family": "ml",
    "dataset": "etf_1d",
    "mechanism": "Time-varying risk premia in equities, duration and gold load on slow macro state "
    "(curve slope, rate changes, VIX, oil, jobless claims, trend and volatility). A heavily "
    "shrunk linear model refit monthly on strictly past months harvests whatever stable part of "
    "that predictability exists; investors whose risk tolerance moves with the cycle pay it.",
    "source": "Campbell & Thompson 2008 (RFS) out-of-sample predictability; Gu, Kelly & Xiu 2020 "
    "(RFS) ML asset pricing",
    # Penalty is lam * n_train on standardized features (about half shrinkage for unit features).
    "params": {"lam": 1.0, "min_months": 60},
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


def _fit_predict(X, y, x_new, lam):
    mu, sd = X.mean(axis=0), X.std(axis=0)
    sd = np.where(sd > 0, sd, 1.0)
    Xs, xs = (X - mu) / sd, (x_new - mu) / sd
    ym = y.mean()
    beta = np.linalg.solve(Xs.T @ Xs + lam * len(y) * np.eye(X.shape[1]), Xs.T @ (y - ym))
    return float(ym + xs @ beta)


def weights(panel, lam, min_months):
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
            if _fit_predict(X[:m][ok], y[:m][ok], X[m], lam) > 0:
                w.iat[firsts[m], col] = 1.0 / len(ASSETS)
    return w.ffill().fillna(0.0)
