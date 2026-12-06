"""Weekly cross-sectional reversal across US sector ETFs (liquidity provision)."""

import numpy as np

META = {
    "id": "rv_sector_reversal",
    "family": "reversal",
    "dataset": "etf_1d",
    "mechanism": "Uninformed flow (rotation trades, fund redemptions) pushes a sector away from "
    "its peers for a few days; liquidity providers who take the other side are paid a premium "
    "as prices revert. Sector-neutral by construction, so market beta is hedged.",
    "source": "Lehmann 1990; Lo & MacKinlay 1990; Nagel 2012 (Evaporating liquidity, RFS)",
    "params": {"lookback": 5, "hold": 5},
}

SECTORS = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY", "XLRE", "XLC"]
MIN_DOLLAR_VOLUME = 5e6  # fixed hygiene filter: excludes stale, thinly traded early prints
MIN_NAMES = 5


def weights(panel, lookback, hold):
    c = panel.close[SECTORS]
    dv = (c * panel.volume[SECTORS]).rolling(63, min_periods=63).median()
    vol = c.pct_change(fill_method=None).rolling(63, min_periods=63).std()
    z = (c / c.shift(lookback) - 1) / (vol * np.sqrt(lookback))
    z = z.where(dv >= MIN_DOLLAR_VOLUME)
    enough = z.notna().sum(axis=1) >= MIN_NAMES
    raw = -z.sub(z.mean(axis=1), axis=0)
    raw = raw.div(raw.abs().sum(axis=1), axis=0).where(enough, 0.0).fillna(0.0)
    return raw.rolling(hold, min_periods=1).mean()
