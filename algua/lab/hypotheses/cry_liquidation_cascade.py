"""Short contracts after a likely forced-selling shock."""

META = {
    "id": "cry_liquidation_cascade",
    "family": "event",
    "dataset": "crypto_1h",
    "mechanism": (
        "Leveraged longs sell into a falling market when liquidated, pushing other accounts "
        "through their margin thresholds. Later forced sellers can pay the short side "
        "if the cascade outlasts its initial high-volume down hour."
    ),
    "source": "Original OHLCV proxy for cascading long liquidations",
    "params": {"baseline_hours": 168, "shock_sigma": 3.0, "volume_multiple": 3.0},
}


def weights(panel, baseline_hours, shock_sigma, volume_multiple):
    ret = panel.close.pct_change(fill_method=None)
    # Compare the latest hour to a preceding week, excluding the trigger bar from the baseline.
    vol = ret.rolling(baseline_hours).std().shift(1)
    typical_volume = panel.volume.rolling(baseline_hours).median().shift(1)
    selloff = ret.lt(-shock_sigma * vol) & vol.gt(0)
    surge = panel.volume.gt(volume_multiple * typical_volume) & typical_volume.gt(0)
    event = (selloff & surge).astype(float)
    return -event.div(event.sum(axis=1), axis=0)
