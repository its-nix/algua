"""Volume-price covariance as a weak proxy for differently informed participants."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "size_weighted_price_disagreement",
    "family": "flow",
    "mechanism": "Informed large participants may transact at systematically different "
    "prices from small uninformed flow. Trade toward the volume-weighted price premium "
    "over the equal-minute mean, before information diffuses. Unlike VWAP reclaim or "
    "trend rules, no price-side transition or directional return is required. Minute "
    "volume is only a proxy for participant size and cannot identify signed flow.",
    "source": "Original volume-price covariance hypothesis; not a measured institutional "
    "imbalance and not a claimed empirical edge.",
    "params": {"premium": 4, "stop": 40, "target": 80},
}


def rule(bars, ctx, p):
    i = 119
    if len(bars) <= i:
        return []
    # Fixed post-auction window avoids mechanically comparing the opening volume spike.
    observed = bars[30:i + 1]
    prices = [_t(b.high) + _t(b.low) + _t(b.close) for b in observed]
    volume = sum(b.volume for b in observed)
    if volume <= 0:
        return []
    weighted = sum(price * b.volume for price, b in zip(prices, observed, strict=True))
    # Cross multiplication retains exact tick comparisons without division roundoff.
    difference = weighted * len(observed) - sum(prices) * volume
    threshold = 3 * p["premium"] * volume * len(observed)
    if abs(difference) < threshold or difference == 0:
        return []
    return [Candidate(i, 1 if difference > 0 else -1, p["stop"], p["target"])]
