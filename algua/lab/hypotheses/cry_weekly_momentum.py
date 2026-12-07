"""Relative strength among listed perpetuals."""

META = {
    "id": "cry_weekly_momentum",
    "family": "momentum",
    "dataset": "crypto_1d",
    "mechanism": (
        "Relative-strength chasers buy recent winners and sell laggards after the initial move. "
        "Gradual portfolio rotation can sustain that demand over the following week."
    ),
    "source": "Liu, Tsyvinski & Wu (2022), Common Risk Factors in Cryptocurrency",
    "params": {"lookback": 14, "tail_fraction": 0.30},
}


def weights(panel, lookback, tail_fraction):
    close = panel.close
    contiguous = close.rolling(lookback + 1).count().eq(lookback + 1)
    momentum = (close / close.shift(lookback) - 1).where(contiguous)
    # Two weeks is one of the paper's weekly horizons. Rebalance at Sunday UTC close.
    signal = momentum.loc[close.index.dayofweek == 6]
    count = signal.count(axis=1)
    slots = (tail_fraction * count).astype(int)
    rank = signal.rank(axis=1, method="first")
    long = rank.gt(count - slots, axis=0)
    short = rank.le(slots, axis=0)
    target = (long.astype(float) - short.astype(float)).div(2 * slots.where(slots > 0), axis=0)
    return target.reindex(close.index, method="ffill", limit=6).where(close.notna())
