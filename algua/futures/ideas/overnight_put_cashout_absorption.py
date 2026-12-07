"""Downside insurance monetization proxy, explicitly not observed options flow."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "overnight_put_cashout_absorption",
    "family": "flow",
    "mechanism": "After an overnight loss, protective-put owners may monetize insurance at "
    "the cash open. Dealers retiring short futures hedges could absorb ongoing cash selling; "
    "higher turnover per range tick with a contracting range below the open proxies that transfer.",
    "source": "original; adjacent to rejected gap fade, but downside-only and conditional on "
    "cash absorption while price is still falling, not proximity to yesterday's close. "
    "Requires options flow to identify the proposed payer; OHLCV alone cannot establish it.",
    "params": {"gap_min": 24, "range_pct": 75, "stop": 40, "target": 80},
}


def rule(bars, ctx, p):
    if len(bars) < 60 or ctx.prior_close is None:
        return []
    opening = _t(bars[0].open)
    if ctx.prior_close - opening < p["gap_min"]:
        return []
    early, late = bars[:30], bars[30:60]
    r1 = max(_t(b.high) for b in early) - min(_t(b.low) for b in early)
    r2 = max(_t(b.high) for b in late) - min(_t(b.low) for b in late)
    v1, v2 = sum(b.volume for b in early), sum(b.volume for b in late)
    if min(r1, r2, v1, v2) <= 0 or r2 * 100 > p["range_pct"] * r1:
        return []
    if v2 * r1 < v1 * r2:
        return []
    if _t(bars[59].close) <= min(opening, _t(bars[29].close)):
        return [Candidate(59, 1, p["stop"], p["target"])]
    return []
