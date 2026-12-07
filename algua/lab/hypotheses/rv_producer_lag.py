"""Commodity producers under-react to their commodity: hedged catch-up trade."""

import numpy as np
import pandas as pd

META = {
    "id": "rv_producer_lag",
    "family": "stat_arb",
    "dataset": "etf_1d",
    "mechanism": "Equity investors in gold miners and energy producers process commodity-price "
    "news slowly (limited attention, different clienteles), so a commodity move is only "
    "partly priced into its producers at first. Holding the producer hedged with beta times "
    "the commodity earns the delayed catch-up from slow equity holders.",
    "source": "Hong, Torous & Valkanov 2007, Do industries lead stock markets? (JFE); "
    "Driesprong, Jacobsen & Maat 2008, Striking oil (JFE)",
    "params": {"lookback": 5, "beta_window": 252},
}

PAIRS = [("GDX", "GLD"), ("XLE", "USO")]  # (producer, commodity)


def weights(panel, lookback, beta_window):
    r = panel.close.pct_change(fill_method=None)
    out = pd.DataFrame(0.0, index=r.index, columns=r.columns)
    for prod, comm in PAIRS:
        cov = r[prod].rolling(beta_window, min_periods=beta_window).cov(r[comm])
        beta = (cov / r[comm].rolling(beta_window, min_periods=beta_window).var()).clip(0, 4)
        move = r[comm].rolling(lookback, min_periods=lookback).sum()
        sd = r[comm].rolling(beta_window, min_periods=beta_window).std() * np.sqrt(lookback)
        pos = (move / sd).clip(-1, 1).where(beta > 0.1, 0.0).fillna(0.0)
        gross = 1 + beta.fillna(0.0)
        out[prod] += pos / gross / len(PAIRS)
        out[comm] += -pos * beta.fillna(0.0) / gross / len(PAIRS)
    return out
