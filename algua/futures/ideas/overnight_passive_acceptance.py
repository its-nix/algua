"""Absence of cash price discovery after a gap, rather than positive ratification."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "overnight_passive_acceptance",
    "family": "flow",
    "mechanism": "Passive liquidity can initially warehouse cash catch-up demand at the new "
    "overnight valuation. An unusually small first-hour displacement despite a material gap "
    "may precede inventory hedging in the gap direction. Unlike large_gap_cash_ratification, "
    "this requires absence of directional cash confirmation, not a farther opening move.",
    "source": "original; delayed intermediary hedge hypothesis, not measured dealer inventory",
    "params": {"gap_min": 32, "quiet_pct": 50, "stop": 40, "target": 80},
}


def rule(bars, ctx, p):
    if len(bars) < 60 or ctx.prior_close is None or len(ctx.history) < 20:
        return []
    opening = _t(bars[0].open)
    gap = opening - ctx.prior_close
    normal_move = median(s.moves[59] for s in ctx.history[-20:])
    if abs(gap) < p["gap_min"] or normal_move <= 0:
        return []
    # Reject directional confirmation on either side at the completed hour.
    if abs(_t(bars[59].close) - opening) * 100 > p["quiet_pct"] * normal_move:
        return []
    side = 1 if gap > 0 else -1
    if any(side * (_t(b.close) - ctx.prior_close) <= 0 for b in bars[:60]):
        return []
    return [Candidate(59, side, p["stop"], p["target"])]
