"""First recovery of the opening mark after a material morning underwater spell."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "afternoon_risk_budget_restoration",
    "family": "flow",
    "mechanism": "Long-biased discretionary books may resume buying when recovery of the "
    "cash opening mark restores intraday risk headroom after a morning loss. Buy the first "
    "afternoon recovery; unlike daily_loss_limit_cascade this tests reversible risk throttles, "
    "not forced sales, and unlike prior_mark_recross_anchor it follows rather than fades recovery.",
    "source": "original; reversible intraday risk-budget conjecture, not a universal broker rule",
    "params": {"drawdown": 48, "stop": 36, "target": 72},
}


def rule(bars, ctx, p):
    if len(bars) < 271:
        return []
    opening = _t(bars[0].open)
    closes = [_t(b.close) for b in bars[:270]]
    if opening - min(closes) < p["drawdown"]:
        return []
    # A sustained underwater spell excludes a momentary sweep of the opening print.
    if sum(c < opening for c in closes[180:270]) < 75 or closes[-1] >= opening:
        return []
    for i in range(270, min(345, len(bars))):
        if _t(bars[i].close) >= opening:
            return [Candidate(i, 1, p["stop"], p["target"])]
    return []
