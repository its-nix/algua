"""Test whether overnight winners underperform intraday across US sector ETFs."""

import numpy as np

META = {
    "id": "cal_overnight_tug",
    "family": "microstructure",
    "dataset": "etf_1d",
    "mode": "intraday",
    "mechanism": "Investors who submit overnight orders repeatedly bid up the same sectors. "
    "Daytime liquidity providers earn the reversal by selling overnight winners and buying losers.",
    "source": "Lou, Polk & Skouras (2019), A Tug of War: Overnight Versus "
    "Intraday Expected Returns",
    "params": {"lookback": 21},
}

SECTORS = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]


def weights(panel, lookback):
    # Original nine Select Sector SPDRs avoid changes in the ranking universe.
    overnight = np.log(panel.open[SECTORS] / panel.close[SECTORS].shift(1))
    signal = overnight.rolling(lookback).sum().dropna()
    rank = signal.rank(axis=1, method="average", ascending=False)
    centered = rank.sub(rank.mean(axis=1), axis=0)
    return centered.div(centered.abs().sum(axis=1), axis=0)
