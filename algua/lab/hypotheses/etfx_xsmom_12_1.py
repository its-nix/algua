"""Cross-sectional 12-1 momentum across asset classes, ranked within each class."""

import numpy as np
import pandas as pd

META = {
    "id": "etfx_xsmom_12_1",
    "family": "momentum",
    "dataset": "etf_1d",
    "mechanism": "Investors under-react to slowly diffusing news and then chase it, so assets that "
    "outperformed their asset-class peers over the past year (skipping the last month, which "
    "reverses) keep outperforming. Paid by slow-moving/benchmark-anchored capital; persists "
    "because it carries crash risk and needs a long-short book.",
    "source": "Asness, Moskowitz & Pedersen 2013, Value and Momentum Everywhere (JF); "
    "Jegadeesh & Titman 1993",
    "params": {"lookback": 252, "skip": 21},
}

# Static asset-class taxonomy (known in advance, not data-derived). BIL is cash and excluded.
GROUPS = {
    "us_equity": "SPY QQQ IWM DIA MDY IWD IWF IWN IWO",
    "sectors": "XLB XLE XLF XLI XLK XLP XLU XLV XLY XLRE XLC",
    "countries": "EFA EEM EWJ EWG EWU EWC EWA EWZ EWH EWT EWY FXI EWW EWS EWP EWI EWQ EWL EWN "
    "EWD INDA",
    "bonds": "SHY IEI IEF TLT TIP LQD HYG EMB AGG MUB",
    "commodities": "GLD SLV USO UNG DBA DBC DBB GDX",
    "currencies": "UUP FXE FXY FXB FXA FXC FXF",
    "real_estate": "VNQ IYR",
}
VOL_WINDOW = 63  # standard 3-month risk estimate, not a tuned parameter
VOL_FLOOR = 0.03  # annualised; stops the shortest bonds from dominating inverse-vol sizing


def _monthly(w: pd.DataFrame) -> pd.DataFrame:
    """Hold the weights decided at the first bar of each month (causal: needs no future bar)."""
    month = pd.Series(w.index.year * 12 + w.index.month, index=w.index)
    first = (month.diff() != 0).to_numpy()
    return w.fillna(0.0)[first].reindex(w.index).ffill()


def weights(panel, lookback, skip):
    close = panel.close
    ret = close.pct_change(fill_method=None)
    vol = (ret.rolling(VOL_WINDOW).std() * np.sqrt(252)).clip(lower=VOL_FLOOR)
    mom = close.shift(skip) / close.shift(lookback) - 1
    score = mom / (vol * np.sqrt((lookback - skip) / 252))  # risk-adjusted past return
    out = pd.DataFrame(0.0, index=close.index, columns=close.columns)
    for members in GROUPS.values():
        cols = [c for c in members.split() if c in close.columns]
        s = score[cols]
        n = s.notna().sum(axis=1)
        z = s.sub(s.mean(axis=1), axis=0).div(s.std(axis=1), axis=0)
        z = z.where(n >= 3, 0.0).fillna(0.0)  # need >=3 peers for a ranking
        raw = z / vol[cols]  # risk-parity sizing inside the class
        long, short = raw.clip(lower=0), -raw.clip(upper=0)
        long = long.div(long.sum(axis=1).where(lambda x: x > 0), axis=0).fillna(0.0)
        short = short.div(short.sum(axis=1).where(lambda x: x > 0), axis=0).fillna(0.0)
        out[cols] = 0.5 * (long - short)  # dollar-neutral, equal gross per class
    total = out.abs().sum(axis=1)
    return _monthly(out.div(total.where(total > 0), axis=0))
