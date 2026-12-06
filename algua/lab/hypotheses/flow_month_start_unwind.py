"""Inventory release after, rather than front-running before, pension rebalancing."""

import numpy as np
import pandas as pd

META = {
    "id": "flow_month_start_unwind",
    "family": "flow",
    "dataset": "etf_1d",
    "mechanism": "After month-end mandates finish, dealers unwind the inventory absorbed "
    "from pension rebalancers. Buy the prior month's stock/bond winner, which rebalancers "
    "sold, during the first week; temporary price concessions pay the liquidity supplier.",
    "source": "Original post-flow prediction; lab-loop priority 4; Harvey et al. rebalancing",
    "params": {"hold_days": 5, "risk_window": 63},
}


def weights(panel, hold_days, risk_window):
    close = panel.close[["SPY", "TLT"]]
    vol = close.pct_change(fill_method=None).rolling(int(risk_window)).std()
    month = pd.Series(close.index.strftime("%Y-%m"), index=close.index)
    first = month.ne(month.shift())
    # Causal running month return; freeze the completed month on first new-month close.
    lr = np.log(close).diff()
    relative = lr["SPY"] / vol["SPY"] - lr["TLT"] / vol["TLT"]
    mtd = relative.groupby(month).cumsum()
    side = np.sign(mtd.shift()).where(first).ffill()
    age = month.groupby(month, sort=False).cumcount()
    side = side.where(age < int(hold_days), 0).fillna(0)
    inverse = 1 / vol.replace(0, np.nan)
    share = inverse.div(inverse.sum(axis=1), axis=0)
    out = pd.DataFrame(0.0, index=close.index, columns=panel.close.columns)
    out["SPY"] = (side * share["SPY"]).fillna(0)
    out["TLT"] = (-side * share["TLT"]).fillna(0)
    return out.where(panel.close.notna())
