"""Variance risk premium (VIX^2 minus realized variance) predicts equity returns."""

import numpy as np
import pandas as pd

META = {
    "id": "macro_vrp_btz",
    "family": "volatility",
    "dataset": "etf_1d",
    "mechanism": "The gap between implied and realized variance measures aggregate risk aversion "
    "(macro uncertainty). When it is high, investors demand a higher equity premium over the "
    "following months; the hedgers who overpay for variance pay you by selling equities cheap.",
    "source": "Bollerslev, Tauchen & Zhou 2009 (RFS), Expected stock returns and variance risk "
    "premia",
    "params": {"rv_window": 21, "rank_window": 756},
}


def weights(panel, rv_window, rank_window):
    vix = panel.extra["fred"]["VIXCLS"]  # already lagged one day by publication delay
    spy = panel.close["SPY"]
    implied = (vix / 100.0) ** 2 / 12.0  # monthly implied variance
    realized = np.log(spy).diff().pow(2).rolling(rv_window).sum() * 21.0 / rv_window
    vrp = implied - realized
    rank = vrp.rolling(rank_window).rank(pct=True)
    w = pd.DataFrame(0.0, index=panel.close.index, columns=panel.close.columns)
    w["SPY"] = rank.fillna(0.0)
    return w
