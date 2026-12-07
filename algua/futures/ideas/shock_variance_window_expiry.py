"""Supply liquidity when an old shock mechanically leaves a rolling risk estimate."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "shock_variance_window_expiry",
    "family": "reversion",
    "mechanism": "Liquidity suppliers using finite rolling risk windows may restore "
    "inventory capacity when a large return expires from the estimator. Fade the still "
    "unrepaired shock at that mechanical capacity release, rather than immediately "
    "insuring an isolated jump or waiting for an arbitrary cooling threshold.",
    "source": "original; hypothetical finite-window dealer risk constraint, not observed limits",
    "params": {"window": 20, "shock": 20, "drop_pct": 25, "stop": 28, "target": 36},
}


def rule(bars, ctx, p):
    n = p["window"]
    if n < 2:
        return []
    returns = [0]
    for i in range(1, min(330, len(bars))):
        close = _t(bars[i].close)
        returns.append(close - _t(bars[i - 1].close))
        if i < n + 15:
            continue
        shock_index = i - n
        shock = returns[shock_index]
        if abs(shock) < p["shock"]:
            continue
        old_risk = sum(r * r for r in returns[i - n : i])
        reduction = shock * shock - returns[i] * returns[i]
        if old_risk <= 0 or 100 * reduction < p["drop_pct"] * old_risk:
            continue
        side = 1 if shock > 0 else -1
        residual = side * (close - _t(bars[shock_index - 1].close))
        # Require unrepaired impact, but not further expansion beyond twice the shock.
        if abs(shock) // 2 <= residual <= 2 * abs(shock):
            return [Candidate(i, -side, p["stop"], p["target"])]
    return []
