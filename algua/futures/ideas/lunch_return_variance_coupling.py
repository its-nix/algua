"""Infer which direction raises hedging risk, independent of the variance level."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "lunch_return_variance_coupling",
    "family": "volatility",
    "mechanism": "If up moves, rather than down moves, repeatedly precede higher variance, "
    "upside protection may be the scarce hedge; the usual downside case reverses the sign. "
    "Trade toward the direction that increases subsequent hedging risk as thin liquidity "
    "amplifies insurance buyers' demand.",
    "source": "original; speculative return-to-future-variance coupling proxy. Unlike "
    "downside_variance_ratchet or closing_skew_hedge_retirement, use lagged covariance, "
    "not a variance increase or signed cubic exposure; option positions are unavailable",
    "params": {"coupling_pct": 40, "stop": 40, "target": 80},
}


def rule(bars, ctx, p):
    for i in (179, 209, 239, 269):
        if i >= len(bars):
            break
        changes, variances = [], []
        for start in range(i - 89, i + 1, 5):
            returns = [_t(bars[j].close) - _t(bars[j - 1].close)
                       for j in range(start, start + 5)]
            changes.append(sum(returns))
            variances.append(sum(r * r for r in returns))
        # Signed block return leads the NEXT block's change in variance.
        x = changes[:-1]
        y = [variances[k + 1] - variances[k] for k in range(17)]
        products = [(17 * a - sum(x)) * (17 * b - sum(y))
                    for a, b in zip(x, y, strict=True)]
        gross, coupling = sum(abs(v) for v in products), sum(products)
        if gross and 100 * abs(coupling) >= p["coupling_pct"] * gross:
            return [Candidate(i, 1 if coupling > 0 else -1, p["stop"], p["target"])]
    return []
