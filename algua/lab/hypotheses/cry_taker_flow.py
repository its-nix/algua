"""Follow persistent coin-specific taker imbalance."""

META = {
    "id": "cry_taker_flow",
    "family": "flow",
    "dataset": "crypto_1h",
    "mechanism": (
        "Investors splitting large directional orders across hours keep crossing the spread "
        "after their first fills. An imbalance within a contract can reveal the remaining "
        "pressure, and later takers pay the earlier position through price impact."
    ),
    "source": "Makarov & Schoar (2020), Trading and Arbitrage in Cryptocurrency Markets",
    "params": {"flow_hours": 4},
}


def weights(panel, flow_hours):
    volume = panel.volume.where(panel.close.notna())
    buy = panel.extra["taker_buy_quote"].where(panel.close.notna())
    # A four-hour flow window targets order splitting within half a standard funding cycle.
    total = volume.rolling(flow_hours).sum()
    imbalance = 2 * buy.rolling(flow_hours).sum() / total.where(total > 0) - 1
    raw = imbalance.sub(imbalance.mean(axis=1), axis=0)
    return raw.div(raw.abs().sum(axis=1), axis=0)
