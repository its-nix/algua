"""52-week-high proximity across equity ETFs (anchoring)."""

import pandas as pd

META = {
    "id": "etfx_52wk_high",
    "family": "momentum",
    "dataset": "etf_1d",
    "mechanism": "Traders anchor on the 52-week high: good news that pushes a price near its high "
    "is under-reacted to (reluctance to bid through the anchor), and bad news far below the high "
    "is too. Assets nearest their 52-week high keep outperforming those furthest from it. Paid by "
    "anchoring traders; persists because it is a stable behavioural bias.",
    "source": "George & Hwang 2004, The 52-Week High and Momentum Investing (JF)",
    "params": {"window": 252, "frac": 0.3},
}

EQUITY = (
    "SPY QQQ IWM DIA MDY IWD IWF IWN IWO XLB XLE XLF XLI XLK XLP XLU XLV XLY XLRE XLC "
    "EFA EEM EWJ EWG EWU EWC EWA EWZ EWH EWT EWY FXI EWW EWS EWP EWI EWQ EWL EWN EWD INDA "
    "VNQ IYR"
).split()


def _monthly(w: pd.DataFrame) -> pd.DataFrame:
    month = pd.Series(w.index.year * 12 + w.index.month, index=w.index)
    first = (month.diff() != 0).to_numpy()
    return w.fillna(0.0)[first].reindex(w.index).ffill()


def weights(panel, window, frac):
    close = panel.close[[c for c in EQUITY if c in panel.close.columns]]
    high = close.rolling(window, min_periods=window).max()
    prox = close / high
    n = prox.notna().sum(axis=1)
    pct = prox.rank(axis=1, pct=True)
    long = (pct > 1 - frac).astype(float).where(prox.notna(), 0.0)
    short = (pct <= frac).astype(float).where(prox.notna(), 0.0)
    long = long.div(long.sum(axis=1).where(lambda x: x > 0), axis=0)
    short = short.div(short.sum(axis=1).where(lambda x: x > 0), axis=0)
    w = (0.5 * (long - short)).where(n >= 10, 0.0).fillna(0.0)  # GH: equal-weight, $-neutral
    return _monthly(w.reindex(columns=panel.close.columns, fill_value=0.0))
