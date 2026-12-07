"""Follow newly breached percentage-loss limits, not higher realized variance."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "daily_loss_limit_cascade",
    "family": "flow",
    "mechanism": "Leveraged equity holders with daily mark-to-market loss limits may be "
    "forced to sell after a one-percent loss from the prior cash mark. Short a newly "
    "breached percentage threshold as delayed risk reductions reach the market.",
    "source": "original; unobserved risk-limit hypothesis. Unlike downside_variance_ratchet "
    "this needs a large cumulative loss, not accelerating semivariance; unlike "
    "round_number_stop_cascade the boundary is a return from yesterday's mark",
    "params": {"loss_bps": 100, "stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    prior = ctx.prior_close
    if prior is None or prior <= 0 or not bars:
        return []
    boundary = prior * (10000 - p["loss_bps"])
    # Exclude an overnight breach: the risk event must first happen during cash trading.
    if _t(bars[0].open) * 10000 <= boundary:
        return []
    for i, b in enumerate(bars[:300]):
        if _t(b.close) * 10000 <= boundary:
            return [Candidate(i, -1, p["stop"], p["target"])]
    return []
