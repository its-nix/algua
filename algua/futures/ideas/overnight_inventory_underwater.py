"""Trade liquidation beyond a completed gap repair, never toward the gap fill."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "overnight_inventory_underwater",
    "family": "flow",
    "mechanism": "Overnight directional inventory becomes underwater when cash accepts prices "
    "beyond yesterday's close. Its forced exit may extend the move after the gap is already "
    "fully filled; unlike failed gap repair this trades successful repair and its overshoot.",
    "source": "original; overnight inventory liquidation proxy, positions unobserved",
    "params": {"gap_min": 32, "acceptance": 8, "hold": 5, "stop": 32, "target": 64},
}


def rule(bars, ctx, p):
    if not bars or ctx.prior_close is None:
        return []
    gap = _t(bars[0].open) - ctx.prior_close
    if abs(gap) < p["gap_min"]:
        return []
    side = -1 if gap > 0 else 1
    accepted = 0
    for i, bar in enumerate(bars[:180]):
        distance = side * (_t(bar.close) - ctx.prior_close)
        accepted = accepted + 1 if distance >= p["acceptance"] else 0
        if accepted >= p["hold"]:
            return [Candidate(i, side, p["stop"], p["target"])]
    return []
