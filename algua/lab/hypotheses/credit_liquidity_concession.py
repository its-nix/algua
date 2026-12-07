"""Volume-confirmed credit ETF dislocation against a lagged Treasury hedge."""

import numpy as np
import pandas as pd

META = {
    "id": "credit_liquidity_concession",
    "family": "microstructure",
    "dataset": "etf_1d",
    "mechanism": "Heavy credit-ETF selling can outrun authorized participants' capacity to "
    "hedge illiquid bonds. Buy unusually high-volume LQD underperformance versus its Treasury "
    "hedge for one week; urgent sellers pay a temporary liquidity concession, not a forecast "
    "of equity credit spillovers.",
    "source": "Original OHLCV proxy for ETF arbitrage-capacity limits; NAV data unavailable",
    "params": {"lookback": 126, "shock_z": 2.0, "volume_ratio": 1.5, "hold_days": 5},
}


def weights(panel, lookback, shock_z, volume_ratio, hold_days):
    n = int(lookback)
    r = panel.close[["LQD", "IEF"]].pct_change(fill_method=None)
    beta = (r.LQD.rolling(n).cov(r.IEF) / r.IEF.rolling(n).var()).shift(1).clip(0, 3)
    residual = r.LQD - beta * r.IEF
    scale = residual.rolling(n).std().shift(1)
    baseline = panel.volume.LQD.rolling(n).median().shift(1)
    enter = (residual < -shock_z * scale) & (panel.volume.LQD > volume_ratio * baseline)
    out = pd.DataFrame(0.0, index=r.index, columns=panel.close.columns)
    remaining, hedge = 0, 0.0
    for i in range(len(r)):
        if not panel.close[["LQD", "IEF"]].iloc[i].notna().all():
            remaining = 0
        elif remaining == 0 and enter.iloc[i] and np.isfinite(beta.iloc[i]):
            remaining, hedge = int(hold_days), float(beta.iloc[i])
        if remaining > 0:
            out.iloc[i, out.columns.get_loc("LQD")] = 1 / (1 + hedge)
            out.iloc[i, out.columns.get_loc("IEF")] = -hedge / (1 + hedge)
            remaining -= 1
    return out.where(panel.close.notna())
