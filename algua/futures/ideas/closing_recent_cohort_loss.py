"""Late inventory age and distributed losses rather than a session VWAP crossing."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "closing_recent_cohort_loss",
    "family": "flow",
    "mechanism": "Directional afternoon entrants with same-day mandates may liquidate "
    "together when most of their recent transaction-price cohort is underwater. "
    "Follow that liquidation at the closing deadline; old morning inventory is excluded.",
    "source": "Original inventory-age proxy. Bar volume is not signed ownership; the "
    "cohort interpretation is a falsifiable assumption, not an observed position book.",
    "params": {"loss_ticks": 12, "underwater_pct": 70, "stop": 32, "target": 56},
}


def rule(bars, ctx, p):
    if len(bars) <= 344:
        return []
    cohort = bars[270:330]
    move = _t(cohort[-1].close) - _t(cohort[0].open)
    if abs(move) < p["loss_ticks"] or move == 0:
        return []
    side = 1 if move > 0 else -1
    volume = sum(b.volume for b in cohort)
    if volume <= 0:
        return []
    close = _t(bars[344].close)
    losing = sum(
        b.volume for b in cohort
        if side * (_t(b.close) - close) >= p["loss_ticks"]
    )
    if losing * 100 >= p["underwater_pct"] * volume:
        return [Candidate(344, -side, p["stop"], p["target"])]
    return []
