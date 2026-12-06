"""Conditional Treasury continuation from mortgage duration extension hedging."""

import pandas as pd

META = {
    "id": "rates_convexity_extension",
    "family": "flow",
    "dataset": "etf_1d",
    "mechanism": "A sharp rate rise slows mortgage prepayments and lengthens mortgage duration. "
    "Mortgage investors must sell duration to restore hedges, extending Treasury weakness "
    "over the next week. This is asymmetric forced convexity hedging, not unconditional trend.",
    "source": "Original price/rate proxy for mortgage negative-convexity hedging",
    "params": {"shock_days": 5, "yield_jump_bps": 25.0, "hold_days": 5},
}


def weights(panel, shock_days, yield_jump_bps, hold_days):
    close = panel.close
    # DGS10 is already publication-lagged by the loader, in percentage points.
    y = panel.extra["fred"]["DGS10"]
    jump = y.diff(int(shock_days)) * 100
    high = jump.gt(yield_jump_bps)
    trigger = high & ~high.shift(1, fill_value=False)
    out = pd.DataFrame(0.0, index=close.index, columns=close.columns)
    remaining = 0
    for i in range(len(close)):
        if not close[["TLT", "SHY"]].iloc[i].notna().all():
            remaining = 0
        elif remaining == 0 and trigger.iloc[i]:
            remaining = int(hold_days)
        if remaining > 0:
            out.iloc[i, out.columns.get_loc("TLT")] = -0.5
            out.iloc[i, out.columns.get_loc("SHY")] = 0.5
            remaining -= 1
    return out.where(close.notna())
