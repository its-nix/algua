"""Average-correlation equity timing: high sector co-movement signals high aggregate risk premium."""

import numpy as np
import pandas as pd

META = {
    "id": "etfx_corr_risk",
    "family": "macro",
    "dataset": "etf_1d",
    "mechanism": "Most of the market's variance that is priced is common (systematic) risk; when "
    "the average correlation between sectors is high, aggregate risk is high and investors demand "
    "a higher equity premium, while idiosyncratic variance is not priced. Sizing SPY by the "
    "trailing-ranked average sector correlation earns that time-varying premium. Paid by "
    "risk-averse investors who de-risk in high-correlation states.",
    "source": "Pollet & Wilson 2010, Average correlation and stock market returns (JFE)",
    "params": {"corr_window": 63, "rank_window": 756},
}

SECTORS = "XLB XLE XLF XLI XLK XLP XLU XLV XLY".split()  # the nine 1998 SPDR sectors


def _monthly(w: pd.DataFrame) -> pd.DataFrame:
    month = pd.Series(w.index.year * 12 + w.index.month, index=w.index)
    first = (month.diff() != 0).to_numpy()
    return w.fillna(0.0)[first].reindex(w.index).ffill()


def weights(panel, corr_window, rank_window):
    ret = panel.close[SECTORS].pct_change(fill_method=None)
    n = len(SECTORS)
    # Average pairwise correlation from the equal-weight portfolio variance identity.
    var_p = ret.mean(axis=1).rolling(corr_window).var()
    sd = ret.rolling(corr_window).std()
    sum_var = (sd**2).sum(axis=1, min_count=n)
    sum_sd = sd.sum(axis=1, min_count=n)
    rho = (var_p * n**2 - sum_var) / (sum_sd**2 - sum_var)
    rank = rho.rolling(rank_window, min_periods=rank_window // 2).rank(pct=True)
    w = pd.DataFrame(0.0, index=panel.close.index, columns=panel.close.columns)
    w["SPY"] = rank.replace([np.inf, -np.inf], np.nan).fillna(0.0)  # 0..1 long-only
    return _monthly(w)
