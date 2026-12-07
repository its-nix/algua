"""Test a directional hedge release from declining variance, without a price rebound."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "cash_variance_decay_hedge_bid",
    "family": "volatility",
    "mechanism": "Dealers long downside protection may buy back short delta hedges as "
    "intraday uncertainty decays. A sharp fall in realized variance while cash remains above "
    "its open is a proxy for put-delta retirement, not a dip-buying or drawdown-recovery signal.",
    "source": "original; unlike afternoon_risk_budget_restoration no underwater spell or "
    "opening-mark recross is required; unlike stress_cooling_inventory_fade direction is always "
    "long. Dealer positioning and implied volatility are missing, so the vanna premise "
    "is unverified.",
    "params": {"variance_pct": 40, "stop": 40, "target": 80},
}


def rule(bars, ctx, p):
    if len(bars) < 120:
        return []
    prices = [_t(bars[0].open), *(_t(b.close) for b in bars[:120])]
    returns = [b - a for a, b in zip(prices[:-1], prices[1:], strict=True)]
    first = sum(x * x for x in returns[:60])
    second = sum(x * x for x in returns[60:120])
    if first <= 0 or second * 100 > p["variance_pct"] * first:
        return []
    if prices[-1] > prices[0]:
        return [Candidate(119, 1, p["stop"], p["target"])]
    return []
