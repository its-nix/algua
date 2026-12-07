"""Require active cash opposition and its absorption, not passive gap acceptance."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "overnight_countershock_absorption",
    "family": "flow",
    "mechanism": "Cash contrarians initially push against overnight repricing, but renewed "
    "turnover repairs their impact. If informed counterparties absorb that supply, contrarians "
    "subsequently pay to cover in the overnight direction.",
    "source": "original; distinct from quiet overnight_passive_acceptance and simple "
    "large_gap_cash_ratification: requires a countershock and partial repair on at least "
    "half the initial turnover, "
    "without requiring a new cash high or a touch of the prior close. Volume is not signed flow.",
    "params": {"gap_min": 24, "countershock": 12, "stop": 36, "target": 80},
}


def rule(bars, ctx, p):
    if len(bars) < 20 or ctx.prior_close is None:
        return []
    opening = _t(bars[0].open)
    gap = opening - ctx.prior_close
    if abs(gap) < p["gap_min"]:
        return []
    side = 1 if gap > 0 else -1
    first = side * (_t(bars[9].close) - opening)
    last = side * (_t(bars[19].close) - opening)
    v1 = sum(b.volume for b in bars[:10])
    v2 = sum(b.volume for b in bars[10:20])
    if first <= -p["countershock"] and 2 * last >= first and v1 > 0 and 2 * v2 >= v1:
        return [Candidate(19, side, p["stop"], p["target"])]
    return []
