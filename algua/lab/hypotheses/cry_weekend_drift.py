"""Long BTC over the UTC weekend when weekday dealers step back."""

META = {
    "id": "cry_weekend_drift",
    "family": "seasonality",
    "dataset": "crypto_1h",
    "mechanism": (
        "Weekend retail net buyers pay more for immediacy when traditional-market dealers "
        "staff down. A long BTC position held through that window tests for positive drift "
        "from the resulting imbalance."
    ),
    "source": "Original calendar hypothesis",
    "params": {"vol_hours": 168, "hourly_risk_budget": 0.005},
}


def weights(panel, vol_hours, hourly_risk_budget):
    close = panel.close
    btc = close["BTCUSDT"]
    vol = btc.pct_change(fill_method=None).rolling(vol_hours).std()
    # Estimate risk over one week and size once at the Friday-to-Saturday boundary.
    entry = (close.index.dayofweek == 4) & (close.index.hour == 23)
    next_hour = close.index.shift(freq="h")
    weekend = next_hour.dayofweek >= 5
    size = (hourly_risk_budget / vol.where(vol > 0)).clip(upper=1)
    result = close * 0.0
    result["BTCUSDT"] = size.where(entry).ffill(limit=47).where(weekend & btc.notna(), 0.0)
    return result
