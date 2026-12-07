"""Sell contracts priced for a repeat of an outsized upside day."""

META = {
    "id": "cry_upside_lottery",
    "family": "value",
    "dataset": "crypto_1d",
    "mechanism": (
        "Lottery-seeking buyers overpay for a chance to repeat a recent outsized gain. "
        "If that preference persists, shorting the most salient upside tails against "
        "less pronounced standardized tails earns the overpricing."
    ),
    "source": "Original crypto test of the MAX effect, scaled by each coin's realized volatility",
    "params": {"tail_days": 30},
}


def weights(panel, tail_days):
    ret = panel.close.pct_change(fill_method=None)
    # Compare the largest up day within a month after scaling out total volatility.
    vol = ret.rolling(tail_days).std()
    upside = ret.rolling(tail_days).max() / vol.where(vol > 0)
    rank = upside.rank(axis=1, pct=True)
    raw = rank.rsub(rank.mean(axis=1), axis=0)
    return raw.div(raw.abs().sum(axis=1), axis=0)
