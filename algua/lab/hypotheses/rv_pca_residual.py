"""Statistical-factor (PCA) residual mean reversion across the ETF universe."""

import numpy as np
import pandas as pd

META = {
    "id": "rv_pca_residual",
    "family": "stat_arb",
    "dataset": "etf_1d",
    "mechanism": "After removing the few statistical factors that drive the whole cross-asset "
    "ETF universe, each ETF's idiosyncratic residual is largely flow noise (creations, "
    "redemptions, rotation); when the cumulative residual is stretched relative to its own "
    "mean-reverting (OU) dynamics it tends to revert. The factor-hedged book is paid by the "
    "impatient flow it absorbs.",
    "source": "Avellaneda & Lee 2010, Statistical arbitrage in the US equities market "
    "(Quantitative Finance)",
    "params": {"window": 60, "n_factors": 5, "entry": 1.25},
}

CORR_WINDOW = 252
REFIT = 21          # PCA eigenportfolios refreshed monthly
CLOSE_SHORT, CLOSE_LONG = 0.75, 0.5  # Avellaneda-Lee exit thresholds
MAX_B = np.exp(-252 / 30 / 252)      # require mean-reversion half-life well under the window
MIN_DOLLAR_VOLUME = 5e6
MIN_NAMES = 15


def weights(panel, window, n_factors, entry):
    close = panel.close
    r = close.pct_change(fill_method=None)
    dv = (close * panel.volume).rolling(63, min_periods=63).median()
    R, DV = r.to_numpy(), dv.to_numpy()
    T, N = R.shape
    state = np.zeros(N)
    out = np.zeros((T, N))
    Q, elig_q = None, None
    for t in range(CORR_WINDOW, T):
        hist = R[t - CORR_WINDOW + 1:t + 1]
        elig = (~np.isnan(hist).any(axis=0)) & (DV[t] >= MIN_DOLLAR_VOLUME)
        if Q is None or (t - CORR_WINDOW) % REFIT == 0 or not np.array_equal(elig, elig_q):
            if elig.sum() < MIN_NAMES:
                Q, elig_q = None, None
                state[:] = 0
                continue
            h = hist[:, elig]
            sd = h.std(axis=0, ddof=1)
            corr = np.corrcoef(h, rowvar=False)
            vals, vecs = np.linalg.eigh(corr)
            v = vecs[:, ::-1][:, :n_factors]
            Q = (v / sd[:, None]).T  # eigenportfolio weights (k x n_elig)
            elig_q = elig
        state[~elig] = 0
        Y = R[t - window + 1:t + 1][:, elig]
        F = Y @ Q.T
        X = np.column_stack([np.ones(window), F])
        B, *_ = np.linalg.lstsq(X, Y, rcond=None)
        E = Y - X @ B
        C = np.cumsum(E, axis=0)
        x0, x1 = C[:-1], C[1:]
        mx0, mx1 = x0.mean(axis=0), x1.mean(axis=0)
        b = ((x0 - mx0) * (x1 - mx1)).sum(axis=0) / ((x0 - mx0) ** 2).sum(axis=0)
        a = mx1 - b * mx0
        zeta = x1 - (a + b * x0)
        ok = (b > 0) & (b < MAX_B)
        bb = np.where(ok, b, 0.5)
        m = a / (1 - bb)
        s_eq = np.sqrt(zeta.var(axis=0, ddof=1) / (1 - bb**2))
        s = np.where(ok, (C[-1] - m) / s_eq, 0.0)
        st = state[elig]
        st = np.where((st == 0) & ok & (s > entry), -1.0, st)
        st = np.where((st == 0) & ok & (s < -entry), 1.0, st)
        st = np.where((st == -1) & (s < CLOSE_SHORT), 0.0, st)
        st = np.where((st == 1) & (s > -CLOSE_LONG), 0.0, st)
        state[elig] = st
        if not st.any():
            continue
        w = st * 1.0
        expo = w @ B[1:].T                  # factor exposure of the book (k,)
        w = w - expo @ Q                    # hedge with eigenportfolios
        out[t, np.where(elig)[0]] = w / np.abs(w).sum()
    return pd.DataFrame(out, index=close.index, columns=close.columns)
