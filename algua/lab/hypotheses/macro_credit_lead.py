"""Credit leads equity: rotate SPY <-> IEF on corporate-bond relative momentum."""

import pandas as pd

META = {
    "id": "macro_credit_lead",
    "family": "macro",
    "dataset": "etf_1d",
    "mechanism": "Bond investors are more informed about default risk and react to deteriorating "
    "fundamentals before equity holders; widening credit spreads (corporate bonds lagging "
    "duration-matched Treasuries) foreshadow equity drawdowns. Slow-reacting equity holders pay "
    "you. (FRED ICE spread history begins 2023 in this lake, so LQD/IEF is the spread proxy.)",
    "source": "Gebhardt, Hvidkjaer & Swaminathan 2005 (JFE) stock-bond momentum spillover; "
    "Gilchrist & Zakrajsek 2012 (AER) credit spreads and business cycles",
    "params": {"lookback": 63},
}


def weights(panel, lookback):
    c = panel.close
    rel = (c["LQD"] / c["IEF"]).pct_change(lookback, fill_method=None)
    w = pd.DataFrame(0.0, index=c.index, columns=c.columns)
    risk_on = rel > 0
    known = rel.notna()
    w["SPY"] = (risk_on & known).astype(float)
    w["IEF"] = (~risk_on & known).astype(float)
    return w
