"""Supply liquidity after one day of relative price pressure."""

META = {
    "id": "cry_daily_reversal",
    "family": "reversal",
    "dataset": "crypto_1d",
    "mechanism": (
        "Urgent takers pay for immediate execution and temporarily push coins away from "
        "their peers. Taking the other side can earn the reversal when that pressure ends."
    ),
    "source": "Original application of short-term liquidity provision",
    "params": {"vol_days": 14},
}


def weights(panel, vol_days):
    ret = panel.close.pct_change(fill_method=None)
    prior_vol = ret.rolling(vol_days).std().shift(1)
    shock = ret / prior_vol.where(prior_vol > 0)
    rank = shock.rank(axis=1, pct=True)
    raw = rank.rsub(rank.mean(axis=1), axis=0)
    return raw.div(raw.abs().sum(axis=1), axis=0)
