"""Test whether lower-volume contracts pay investors to bear exit risk."""

META = {
    "id": "cry_liquidity_premium",
    "family": "value",
    "dataset": "crypto_1d",
    "mechanism": (
        "Investors who require quick exits prefer high-turnover perpetuals. Lower-turnover "
        "contracts can offer a return premium to traders willing to warehouse exposure "
        "when the order book is thinner."
    ),
    "source": "Original quote-volume liquidity premium proxy",
    "params": {"volume_days": 30},
}


def weights(panel, volume_days):
    close = panel.close
    # A month of median quote volume limits the effect of one news or liquidation day.
    volume = panel.volume.where(close.notna()).rolling(volume_days).median()
    rank = volume.where(volume > 0).rank(axis=1, pct=True)
    raw = rank.rsub(rank.mean(axis=1), axis=0)
    return raw.div(raw.abs().sum(axis=1), axis=0)
