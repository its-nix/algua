"""Oil carry: long USO in backwardation, short in contango, with roll yield read off USO vs spot."""

import numpy as np
import pandas as pd

META = {
    "id": "etfx_oil_roll_carry",
    "family": "carry",
    "dataset": "etf_1d",
    "mechanism": "Futures in backwardation pay a positive roll yield and an insurance premium to "
    "longs (producers hedge, Keynes' normal backwardation); in contango longs pay storage and "
    "roll losses. The trailing gap between USO's return and the WTI spot change measures the "
    "realised roll yield directly, so its sign says which side earns the carry. Paid by hedgers "
    "and by passive long-only roll capital.",
    "source": "Gorton, Hayashi & Rouwenhorst 2013, The Fundamentals of Commodity Futures Returns "
    "(Rev. Finance); Erb & Harvey 2006; Koijen et al. 2018, Carry",
    "params": {"window": 63},
}


def _monthly(w: pd.DataFrame) -> pd.DataFrame:
    month = pd.Series(w.index.year * 12 + w.index.month, index=w.index)
    first = (month.diff() != 0).to_numpy()
    return w.fillna(0.0)[first].reindex(w.index).ffill()


def weights(panel, window):
    # FRED WTI at bar t is the previous day's spot (1-day publication lag), so compare it with
    # USO's previous close: both measure the same day.
    spot = panel.extra["fred"]["DCOILWTICO"]
    spot = spot.where(spot > 0).ffill()  # April 2020 printed a negative spot
    uso = panel.close["USO"].shift(1)
    roll = np.log(uso / uso.shift(window)) - np.log(spot / spot.shift(window))
    w = pd.DataFrame(0.0, index=panel.close.index, columns=panel.close.columns)
    w["USO"] = np.sign(roll).fillna(0.0)
    return _monthly(w)
