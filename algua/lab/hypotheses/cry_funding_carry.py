"""Earn persistent dispersion in perpetual funding payments."""

META = {
    "id": "cry_funding_carry",
    "family": "carry",
    "dataset": "crypto_1d",
    "mechanism": (
        "Leveraged traders pay the opposite side to hold crowded positions. If their demand "
        "persists, buying low-funding contracts and shorting high-funding contracts collects "
        "payments with reduced net directional exposure."
    ),
    "source": "Schmeling, Schrimpf & Todorov, Crypto Carry (BIS WP 1087), motive",
    "params": {"funding_days": 7},
}


def weights(panel, funding_days):
    # One UTC week smooths settlements. A two-row lag excludes funding at the decision boundary.
    close = panel.close
    paid = panel.extra["funding"].reindex(columns=close.columns)
    observed = paid.shift(2).rolling(funding_days).mean()
    contiguous = close.rolling(funding_days + 2).count().eq(funding_days + 2)
    rank = observed.where(contiguous).rank(axis=1, pct=True)
    raw = rank.rsub(rank.mean(axis=1), axis=0)
    return raw.div(raw.abs().sum(axis=1), axis=0)
