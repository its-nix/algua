"""Treasury curve butterfly mean reversion: belly vs wings."""

import numpy as np
import pandas as pd

META = {
    "id": "rv_treasury_fly",
    "family": "stat_arb",
    "dataset": "etf_1d",
    "mechanism": "Curve curvature (belly vs short and long ends) is pinned by arbitrage "
    "between maturities; supply, index-extension and hedging flows that push the belly rich "
    "or cheap relative to the wings are temporary, so the hedged butterfly reverts and pays "
    "the relative-value trader who absorbs the flow.",
    "source": "Practitioner fixed-income RV; curvature mean reversion in Litterman & Scheinkman "
    "1991 factors; Duarte, Longstaff & Yu 2007 (RFS, fixed-income arbitrage)",
    "params": {"window": 126, "entry_z": 1.0},
}

BELLY, WINGS = "IEF", ["SHY", "TLT"]
MAX_Z = 3.0


def weights(panel, window, entry_z):
    lp = np.log(panel.close[[BELLY] + WINGS])
    y, x = lp[BELLY].to_numpy(), lp[WINGS].to_numpy()
    n = len(lp)
    pos_b = np.zeros(n)
    hedge = np.zeros((n, 2))
    for t in range(window - 1, n):
        yy, xx = y[t - window + 1:t + 1], x[t - window + 1:t + 1]
        if np.isnan(yy).any() or np.isnan(xx).any():
            continue
        X = np.column_stack([np.ones(window), xx])
        coef, *_ = np.linalg.lstsq(X, yy, rcond=None)
        res = yy - X @ coef
        sd = res.std(ddof=3)
        b = coef[1:]
        if sd <= 0 or (b < 0).any():
            continue
        z = res[-1] / sd
        if abs(z) > entry_z:
            pos_b[t] = -np.sign(z) * min(abs(z), MAX_Z) / MAX_Z
            hedge[t] = b
    gross = 1 + hedge.sum(axis=1)
    out = pd.DataFrame(0.0, index=lp.index, columns=panel.close.columns)
    out[BELLY] = pos_b / gross
    for i, w in enumerate(WINGS):
        out[w] = -pos_b * hedge[:, i] / gross
    return out
