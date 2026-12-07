"""Unsigned tail-risk repricing can induce equity sales without a downtrend."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "bilateral_tail_risk_sale",
    "family": "volatility",
    "mechanism": "Long-biased books using tail-sensitive intraday risk estimates may cut "
    "exposure when large shocks appear in both directions. Short after bilateral fat tails, "
    "not after a downside trend, a high prior daily range, or one jump to be faded.",
    "source": "original; stylized tail-sensitive risk-budget conjecture; realized kurtosis "
    "is a proxy, not an observed institutional VaR update",
    "params": {"kurtosis": 5, "stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    for i in (89, 149, 209):
        if len(bars) <= i:
            break
        returns = [_t(bars[j].close) - _t(bars[j - 1].close)
                   for j in range(i - 59, i + 1)]
        n = len(returns)
        # Integer centered returns avoid floating point instability in fourth moments.
        total = sum(returns)
        centered = [n * r - total for r in returns]
        second = sum(r * r for r in centered)
        fourth = sum(r ** 4 for r in centered)
        if second == 0 or n * fourth < p["kurtosis"] * second * second:
            continue
        # Both signed raw shocks exceed twice window RMS: no directional trigger.
        raw_second = sum(r * r for r in returns)
        up, down = max(returns), min(returns)
        if up <= 0 or down >= 0:
            continue
        if min(up * up, down * down) * n < 4 * raw_second:
            continue
        return [Candidate(i, -1, p["stop"], p["target"])]
    return []
