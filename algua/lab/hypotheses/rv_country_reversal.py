"""Short-term cross-sectional reversal across single-country ETFs."""

import numpy as np

META = {
    "id": "rv_country_reversal",
    "family": "reversal",
    "dataset": "etf_1d",
    "mechanism": "Single-country ETFs trade in US hours while their holdings are illiquid or "
    "closed, and creation/redemption arbitrage is costly, so US-hours flow pushes the ETF away "
    "from fair value relative to other countries; the premium/discount reverts within days. "
    "Liquidity providers who fade the relative move are paid by the impatient flow.",
    "source": "Petajisto 2017, Inefficiencies in the pricing of exchange-traded funds (FAJ); "
    "Lehmann 1990",
    "params": {"lookback": 3, "hold": 5},
}

COUNTRIES = ["EWJ", "EWG", "EWU", "EWC", "EWA", "EWZ", "EWH", "EWT", "EWY", "FXI", "EWW",
             "EWS", "EWP", "EWI", "EWQ", "EWL", "EWN", "EWD", "INDA"]
MIN_DOLLAR_VOLUME = 5e6  # fixed hygiene filter: excludes stale, thinly traded early prints
MIN_NAMES = 6


def weights(panel, lookback, hold):
    c = panel.close[COUNTRIES]
    dv = (c * panel.volume[COUNTRIES]).rolling(63, min_periods=63).median()
    vol = c.pct_change(fill_method=None).rolling(63, min_periods=63).std()
    z = (c / c.shift(lookback) - 1) / (vol * np.sqrt(lookback))
    z = z.where(dv >= MIN_DOLLAR_VOLUME)
    enough = z.notna().sum(axis=1) >= MIN_NAMES
    raw = -z.sub(z.mean(axis=1), axis=0)
    raw = raw.div(raw.abs().sum(axis=1), axis=0).where(enough, 0.0).fillna(0.0)
    return raw.rolling(hold, min_periods=1).mean()
