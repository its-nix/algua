"""MAX / lottery effect across equity ETFs: short last month's biggest-jump assets."""

import numpy as np
import pandas as pd

META = {
    "id": "etfx_max_lottery",
    "family": "volatility",
    "dataset": "etf_1d",
    "mechanism": "Investors with a preference for lottery-like payoffs overpay for assets that just "
    "showed extreme positive daily returns, so assets with the highest recent maximum daily "
    "returns subsequently underperform those with the lowest. Paid by lottery-seeking (often "
    "retail/leveraged-ETF) demand; persists because shorting the hyped asset is costly and risky.",
    "source": "Bali, Cakici & Whitelaw 2011, Maxing out: Stocks as lotteries (JFE)",
    "params": {"window": 21},
}

EQUITY = (
    "SPY QQQ IWM DIA MDY IWD IWF IWN IWO XLB XLE XLF XLI XLK XLP XLU XLV XLY XLRE XLC "
    "EFA EEM EWJ EWG EWU EWC EWA EWZ EWH EWT EWY FXI EWW EWS EWP EWI EWQ EWL EWN EWD INDA "
    "VNQ IYR"
).split()
TOP_DAYS = 5  # Bali et al. MAX(5): average of the five largest daily returns
FRAC = 1 / 3


def _monthly(w: pd.DataFrame) -> pd.DataFrame:
    month = pd.Series(w.index.year * 12 + w.index.month, index=w.index)
    first = (month.diff() != 0).to_numpy()
    return w.fillna(0.0)[first].reindex(w.index).ffill()


def weights(panel, window):
    close = panel.close[[c for c in EQUITY if c in panel.close.columns]]
    ret = close.pct_change(fill_method=None)
    # MAX(5): mean of the TOP_DAYS largest daily returns in the trailing window (NaN if any gap).
    mx = ret.rolling(window, min_periods=window).apply(
        lambda x: np.sort(x)[-TOP_DAYS:].mean(), raw=True)
    n = mx.notna().sum(axis=1)
    pct = mx.rank(axis=1, pct=True)
    long = (pct <= FRAC).astype(float).where(mx.notna(), 0.0)  # low MAX
    short = (pct > 1 - FRAC).astype(float).where(mx.notna(), 0.0)  # lottery-like
    long = long.div(long.sum(axis=1).where(lambda x: x > 0), axis=0)
    short = short.div(short.sum(axis=1).where(lambda x: x > 0), axis=0)
    w = (0.5 * (long - short)).where(n >= 10, 0.0).fillna(0.0)
    return _monthly(w.reindex(columns=panel.close.columns, fill_value=0.0))
