"""Test counter-gap allocation flows only after a quiet cash morning."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "overnight_weight_rebalance",
    "family": "flow",
    "mechanism": "An overnight equity repricing changes equity weights for balanced portfolios. "
    "If the cash morning supplies no additional directional information, delayed weight-reset "
    "orders may oppose the overnight move. This is a midday allocation hypothesis, not an "
    "opening gap-fill target or first-half-hour momentum extrapolation.",
    "source": "original; fixed-weight rebalancing hypothesis, allocation flows unobserved",
    "params": {"gap_min": 40, "cash_band": 20, "stop": 40, "target": 64},
}


def rule(bars, ctx, p):
    if len(bars) < 180 or ctx.prior_close is None:
        return []
    opening = _t(bars[0].open)
    gap = opening - ctx.prior_close
    if abs(gap) < p["gap_min"]:
        return []
    # All three hourly endpoints must stay near the new opening valuation.
    if any(abs(_t(bars[i].close) - opening) > p["cash_band"] for i in (59, 119, 179)):
        return []
    return [Candidate(179, -1 if gap > 0 else 1, p["stop"], p["target"])]
