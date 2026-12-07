"""Gold timing on the trend in 10-year real yields (TIPS)."""

import pandas as pd

META = {
    "id": "macro_real_yield_gold",
    "family": "macro",
    "dataset": "etf_1d",
    "mechanism": "Gold has no coupon, so its opportunity cost is the real yield; real yields trend "
    "with the policy cycle and gold investors (ETF flows, central banks) adjust with a lag. "
    "Holding gold while real yields are falling collects that slow re-pricing from late buyers.",
    "source": "Erb & Harvey 2013 (FAJ), The golden dilemma (real-yield link); lagged/trend use "
    "is original",
    "params": {"lookback": 21},
}


def weights(panel, lookback):
    real = panel.extra["fred"]["DFII10"]
    change = real - real.shift(lookback)
    w = pd.DataFrame(0.0, index=panel.close.index, columns=panel.close.columns)
    w["GLD"] = ((change < 0) & change.notna()).astype(float)
    return w
