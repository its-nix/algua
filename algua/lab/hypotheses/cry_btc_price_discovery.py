"""Trade altcoins that have yet to move with an outsized BTC shock."""

import numpy as np

META = {
    "id": "cry_btc_price_discovery",
    "family": "stat_arb",
    "dataset": "crypto_1h",
    "mechanism": (
        "Macro and crypto-wide news reaches BTC first because its market is deeper. "
        "Slower altcoin liquidity providers can leave stale relative prices after a BTC "
        "shock, paying traders who bring the lagging contracts into line."
    ),
    "source": "Original cross-coin price-discovery hypothesis",
    "params": {"beta_hours": 168, "shock_sigma": 2.0},
}


def weights(panel, beta_hours, shock_sigma):
    ret = panel.close.pct_change(fill_method=None)
    btc = ret["BTCUSDT"]
    alt = ret.drop(columns="BTCUSDT")
    # One UTC week of earlier returns estimates the response to a two-sigma BTC move.
    var = btc.rolling(beta_hours).var().shift(1)
    beta = alt.rolling(beta_hours).cov(btc).shift(1).div(var.where(var > 0), axis=0)
    gap = beta.mul(btc, axis=0) - alt
    shock = btc.abs().gt(shock_sigma * np.sqrt(var))
    underreaction = gap.mul(np.sign(btc), axis=0).gt(0) & beta.gt(0)
    raw = gap.where(underreaction & shock.to_numpy()[:, None])
    target = raw.div(raw.abs().sum(axis=1), axis=0)
    return target.reindex(columns=ret.columns)
