"""Equity-to-credit momentum spillover: credit spread exposure follows last month's stock market."""

import numpy as np
import pandas as pd

META = {
    "id": "etfx_credit_spillover",
    "family": "macro",
    "dataset": "etf_1d",
    "mechanism": "Stocks are the more liquid, better-informed claim on firm value; corporate bond "
    "prices (and credit ETF prices, anchored to stale dealer-quoted NAVs) incorporate the same "
    "news with a lag. After a strong equity month, duration-hedged credit keeps outperforming; "
    "after a weak one it keeps lagging. Paid by slow, illiquid credit holders.",
    "source": "Gebhardt, Hvidkjaer & Swaminathan 2005 (stock-bond momentum spillover, JFE); "
    "Haesen, Houweling & van Zundert 2017; Downing, Underwood & Xing 2009 (stocks lead HY bonds)",
    "params": {"lookback": 21},
}

# Credit ETF -> Treasury ETF of similar duration (hedges rate risk, leaves the credit spread).
PAIRS = {"HYG": "IEI", "LQD": "IEF", "EMB": "IEF"}


def weights(panel, lookback):
    close = panel.close
    signal = np.sign(close["SPY"] / close["SPY"].shift(lookback) - 1)
    w = pd.DataFrame(0.0, index=close.index, columns=close.columns)
    for credit, hedge in PAIRS.items():
        both = close[credit].notna() & close[hedge].notna()
        leg = signal.where(both, 0.0).fillna(0.0)
        w[credit] += leg
        w[hedge] -= leg
    gross = w.abs().sum(axis=1)
    return w.div(gross.where(gross > 0), axis=0).fillna(0.0)
