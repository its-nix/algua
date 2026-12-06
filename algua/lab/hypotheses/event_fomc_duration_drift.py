"""Post-announcement duration repricing, not the pre-announcement equity premium."""

import numpy as np
import pandas as pd

from algua.lab.hypotheses.cal_pre_fomc import SCHEDULE

META = {
    "id": "event_fomc_duration_drift",
    "family": "event",
    "dataset": "etf_1d",
    "mechanism": "Slow bond mandates implement revised policy-duration targets over several "
    "sessions after scheduled Fed decisions. Trade in the direction of the announcement-day "
    "long-versus-short Treasury move; delayed institutional reallocators pay the price impact.",
    "source": "Original post-FOMC underreaction hypothesis; existing scheduled decision calendar",
    "params": {"hold_days": 5, "risk_window": 63},
}


def weights(panel, hold_days, risk_window):
    close = panel.close[["TLT", "SHY"]]
    dates = {f"{year}-{day}" for year, days in SCHEDULE.items() for day in days.split()}
    event = close.index.strftime("%Y-%m-%d").isin(dates)
    moves = close.pct_change(fill_method=None)
    signal = np.sign(moves["TLT"] - moves["SHY"])
    vol = moves.rolling(int(risk_window)).std()
    size = (0.10 / (vol["TLT"] * 252**0.5)).clip(upper=1).fillna(0)
    out = pd.DataFrame(0.0, index=close.index, columns=panel.close.columns)
    remaining, position = 0, 0.0
    for i in range(len(close)):
        if event[i]:
            position = float(signal.iloc[i] * size.iloc[i]) if pd.notna(signal.iloc[i]) else 0.0
            remaining = int(hold_days)
        if remaining > 0:
            out.iloc[i, out.columns.get_loc("TLT")] = position / 2
            out.iloc[i, out.columns.get_loc("SHY")] = -position / 2
            remaining -= 1
    return out.where(panel.close.notna())
