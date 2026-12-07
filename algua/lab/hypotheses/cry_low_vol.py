"""Buy stable contracts against high-volatility contracts."""

META = {
    "id": "cry_low_vol",
    "family": "volatility",
    "dataset": "crypto_1d",
    "mechanism": (
        "Speculators chasing the most volatile contracts can bid their prices above what "
        "subsequent returns justify. A long position in quieter contracts earns the spread "
        "if that preference persists."
    ),
    "source": "Original perpetuals test of the low-volatility anomaly",
    "params": {"vol_days": 30},
}


def weights(panel, vol_days):
    # One month estimates the total risk observable to a volatility-seeking trader.
    risk = panel.close.pct_change(fill_method=None).rolling(vol_days).std()
    rank = risk.where(risk > 0).rank(axis=1, pct=True)
    raw = rank.rsub(rank.mean(axis=1), axis=0)
    return raw.div(raw.abs().sum(axis=1), axis=0)
