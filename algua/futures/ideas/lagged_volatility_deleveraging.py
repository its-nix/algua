"""Prior-session volatility information predicts next cash-session exposure cuts."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "lagged_volatility_deleveraging",
    "family": "flow",
    "mechanism": "Volatility-controlled equity mandates may update risk budgets after the "
    "close and execute exposure reductions the following cash morning. A prior range shock "
    "can thus cause selling regardless of the previous day's direction.",
    "source": "original; delayed cross-session volatility targeting, not same-day loss "
    "limits, leveraged ETF daily reset, or downside variance continuation",
    "params": {"lookback": 20, "shock_pct": 150, "entry_minute": 20,
               "stop": 48, "target": 100},
}


def rule(bars, ctx, p):
    n, i = p["lookback"], p["entry_minute"]
    if n < 2 or len(ctx.history) < n + 1 or i >= len(bars):
        return []
    baseline = median(s.range for s in ctx.history[-n - 1:-1])
    if baseline <= 0 or 100 * ctx.history[-1].range < p["shock_pct"] * baseline:
        return []
    # Cash selling must at least be consistent with the hypothesized delayed reduction.
    if _t(bars[i].close) < _t(bars[0].open):
        return [Candidate(i, -1, p["stop"], p["target"])]
    return []
