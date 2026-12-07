"""Join a discontinuous overnight revaluation only when cash trading ratifies it."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "large_gap_cash_ratification",
    "family": "flow",
    "mechanism": "Cash-only allocators unable to rebalance overnight must catch up after "
    "a large valuation jump. A first-quarter-hour move farther in the gap direction "
    "proxies delayed cash demand; no touch of yesterday's close or failed gap repair is required.",
    "source": "original; delayed cash participation hypothesis, not measured allocations",
    "params": {"gap_pct": 60, "confirmation": 8, "stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    if len(bars) < 15 or ctx.prior_close is None or len(ctx.history) < 20:
        return []
    scale = median(s.range for s in ctx.history[-20:])
    opening = _t(bars[0].open)
    gap = opening - ctx.prior_close
    if scale <= 0 or abs(gap) * 100 < p["gap_pct"] * scale or gap == 0:
        return []
    side = 1 if gap > 0 else -1
    if side * (_t(bars[14].close) - opening) < p["confirmation"]:
        return []
    return [Candidate(14, side, p["stop"], p["target"])]
