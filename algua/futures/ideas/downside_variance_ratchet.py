"""Short a change in downside risk even without a large net selloff."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "downside_variance_ratchet",
    "family": "volatility",
    "mechanism": "Loss-sensitive intraday risk limits may cut long inventory when downside "
    "semivariance accelerates despite little net price movement. These delayed sales pay a "
    "short. Unlike choppy_variance_budget_sale this tests the direction and acceleration of "
    "minute risk, not a large two-sided excursion or a historical high-range regime.",
    "source": "original; downside-sensitive inventory risk proxy, risk limits unobserved",
    "params": {"growth_pct": 180, "down_share": 60, "net_band": 24, "stop": 40, "target": 72},
}


def rule(bars, ctx, p):
    for i in (89, 119, 149, 179):
        if i >= len(bars):
            break
        changes = [_t(bars[j].close) - _t(bars[j - 1].close) for j in range(i - 59, i + 1)]
        old = sum(min(x, 0) ** 2 for x in changes[:30])
        down = sum(min(x, 0) ** 2 for x in changes[30:])
        total = sum(x * x for x in changes[30:])
        if old <= 0 or total <= 0:
            continue
        if down * 100 < p["growth_pct"] * old or down * 100 < p["down_share"] * total:
            continue
        if abs(sum(changes[30:])) > p["net_band"]:
            continue
        return [Candidate(i, -1, p["stop"], p["target"])]
    return []
