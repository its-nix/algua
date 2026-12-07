"""Large caps lead small caps: hedged catch-up trade in small-cap ETFs."""

import pandas as pd

META = {
    "id": "rv_leadlag_size",
    "family": "stat_arb",
    "dataset": "etf_1d",
    "mechanism": "Information is impounded into large, heavily followed stocks first; small "
    "caps react with a lag (positive cross-autocorrelation). When the large-cap ETF outruns "
    "its small-cap counterpart on a day, the small-cap leg should catch up the next day, "
    "paid by slow small-cap traders. Long/short within each style pair hedges market beta.",
    "source": "Lo & MacKinlay 1990, When are contrarian profits due to stock market "
    "overreaction? (RFS); Hou 2007 (RFS)",
    "params": {"z_window": 63},
}

PAIRS = [("SPY", "IWM"), ("IWD", "IWN"), ("IWF", "IWO")]  # (large leader, small follower)


def weights(panel, z_window):
    r = panel.close.pct_change(fill_method=None)
    out = pd.DataFrame(0.0, index=r.index, columns=r.columns)
    n = 0
    for big, small in PAIRS:
        gap = r[big] - r[small]
        sd = gap.rolling(z_window, min_periods=z_window).std()
        pos = (gap / sd).clip(-1, 1).fillna(0.0)
        out[small] += pos / 2
        out[big] -= pos / 2
        n += 1
    return out / n
