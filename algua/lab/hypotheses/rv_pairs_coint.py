"""Rolling-regression pairs trading among economically linked ETFs."""

import numpy as np
import pandas as pd

META = {
    "id": "rv_pairs_coint",
    "family": "stat_arb",
    "dataset": "etf_1d",
    "mechanism": "ETFs on economies or assets with a shared fundamental driver (commodity "
    "exporters, Asian financial centres, core and peripheral euro area, precious metals) are "
    "tied by arbitrage-like forces; temporary flow-driven deviations of their log-price spread "
    "revert, paying the trader who supplies the liquidity on the wide leg.",
    "source": "Gatev, Goetzmann & Rouwenhorst 2006 (RFS); Chan 2013, Algorithmic Trading "
    "(EWA/EWC)",
    "params": {"window": 126, "entry_z": 1.0},
}

PAIRS = [("EWA", "EWC"), ("EWH", "EWS"), ("EWG", "EWQ"), ("EWP", "EWI"), ("GLD", "SLV"),
         ("XLB", "XLI")]
MIN_DOLLAR_VOLUME = 5e6
MAX_Z = 3.0


def weights(panel, window, entry_z):
    close = panel.close
    dv = (close * panel.volume).rolling(63, min_periods=63).median()
    out = pd.DataFrame(0.0, index=close.index, columns=close.columns)
    active = pd.Series(0.0, index=close.index)
    for a, b in PAIRS:
        la, lb = np.log(close[a]), np.log(close[b])
        ra, rb = la.rolling(window, min_periods=window), lb.rolling(window, min_periods=window)
        cov = la.rolling(window, min_periods=window).cov(lb)
        var_a, var_b = ra.var(), rb.var()
        beta = cov / var_b
        resid = la - (ra.mean() - beta * rb.mean()) - beta * lb
        rho2 = (cov**2 / (var_a * var_b)).clip(upper=0.999)
        sd = np.sqrt(var_a * (1 - rho2))
        z = resid / sd
        ok = (dv[a] >= MIN_DOLLAR_VOLUME) & (dv[b] >= MIN_DOLLAR_VOLUME) & beta.between(0.2, 5)
        pos = (-np.sign(z) * (z.abs().clip(upper=MAX_Z) / MAX_Z)).where(z.abs() > entry_z, 0.0)
        pos = pos.where(ok, 0.0).fillna(0.0)
        hedge = beta.where(ok).fillna(0.0)
        gross = 1 + hedge
        out[a] += pos / gross
        out[b] += -pos * hedge / gross
        active += ok.astype(float)
    return out.div(active.where(active > 0, 1.0), axis=0)
