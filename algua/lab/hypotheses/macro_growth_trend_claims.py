"""Growth-trend timing: leave SPY only when price trend AND jobless-claims trend are both bad."""

import pandas as pd

META = {
    "id": "macro_growth_trend_claims",
    "family": "macro",
    "dataset": "etf_1d",
    "mechanism": "Trend-following exits are costly whipsaws outside recessions; large bear markets "
    "coincide with labour-market deterioration. Requiring rising initial claims (year over year) "
    "before acting on a broken price trend keeps the recession-avoidance and drops most "
    "whipsaws. Investors who hold through recessions pay you the avoided drawdown.",
    "source": "Philosophical Economics (J. Livermore) 2016, Growth-Trend Timing; Faber 2007 "
    "(10-month trend)",
    "params": {"ma_window": 200},
}


def weights(panel, ma_window):
    spy = panel.close["SPY"]
    claims = panel.extra["fred"]["ICSA"].rolling(20).mean()  # ~4-week average, lagged 7 days
    claims_rising = claims / claims.shift(252) - 1 > 0
    below_trend = spy < spy.rolling(ma_window).mean()
    known = claims.shift(252).notna() & spy.rolling(ma_window).mean().notna()
    w = pd.DataFrame(0.0, index=panel.close.index, columns=panel.close.columns)
    w["SPY"] = (~(claims_rising & below_trend) & known).astype(float)
    return w
