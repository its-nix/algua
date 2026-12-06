"""Frog-in-the-pan: momentum only where the past move arrived continuously."""

import numpy as np
import pandas as pd

META = {
    "id": "etfx_fip",
    "family": "momentum",
    "dataset": "etf_1d",
    "mechanism": "Limited attention: information arriving in many small steps (continuous) is "
    "under-reacted to far more than the same news arriving in a few salient jumps. Momentum "
    "concentrated in winners/losers with continuous paths (low information discreteness) should "
    "persist; discrete movers are already priced. Paid by inattentive investors.",
    "source": "Da, Gurun & Warachka 2014, Frog in the Pan (RFS)",
    "params": {"lookback": 252, "skip": 21},
}

EQUITY = (
    "SPY QQQ IWM DIA MDY IWD IWF IWN IWO XLB XLE XLF XLI XLK XLP XLU XLV XLY XLRE XLC "
    "EFA EEM EWJ EWG EWU EWC EWA EWZ EWH EWT EWY FXI EWW EWS EWP EWI EWQ EWL EWN EWD INDA "
    "VNQ IYR"
).split()
FRAC = 1 / 3  # DGW: momentum terciles, then split on ID


def _monthly(w: pd.DataFrame) -> pd.DataFrame:
    month = pd.Series(w.index.year * 12 + w.index.month, index=w.index)
    first = (month.diff() != 0).to_numpy()
    return w.fillna(0.0)[first].reindex(w.index).ffill()


def weights(panel, lookback, skip):
    close = panel.close[[c for c in EQUITY if c in panel.close.columns]]
    ret = close.pct_change(fill_method=None)
    span = lookback - skip
    pret = close.shift(skip) / close.shift(lookback) - 1
    pos = (ret > 0).astype(float).where(ret.notna()).shift(skip).rolling(span).mean()
    neg = (ret < 0).astype(float).where(ret.notna()).shift(skip).rolling(span).mean()
    info_disc = np.sign(pret) * (neg - pos)  # low (negative) = continuous information
    ok = pret.notna() & info_disc.notna()
    n = ok.sum(axis=1)
    pct = pret.where(ok).rank(axis=1, pct=True)
    winners, losers = pct > 1 - FRAC, pct <= FRAC
    # Continuous = ID below the median ID of its own momentum group.
    id_w = info_disc.where(winners)
    id_l = info_disc.where(losers)
    long = (id_w.le(id_w.median(axis=1), axis=0) & winners).astype(float)
    short = (id_l.le(id_l.median(axis=1), axis=0) & losers).astype(float)
    long = long.div(long.sum(axis=1).where(lambda x: x > 0), axis=0)
    short = short.div(short.sum(axis=1).where(lambda x: x > 0), axis=0)
    w = (0.5 * (long - short)).where(n >= 10, 0.0).fillna(0.0)
    return _monthly(w.reindex(columns=panel.close.columns, fill_value=0.0))
