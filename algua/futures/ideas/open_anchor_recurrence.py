"""Historical recurrence of the cash opening anchor selects liquidity provision."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "open_anchor_recurrence",
    "family": "volatility",
    "mechanism": "Repeated returns to the cash opening price allow market makers to recycle "
    "inventory and fade renewed departures. When past sessions rarely revisit that anchor, "
    "the same departure may force opening-price execution mandates to chase instead.",
    "source": "original; historical anchor occupation, not endpoint excursion survival or VWAP",
    "params": {"history": 30, "occupation_pct": 25, "departure_pct": 20,
               "stop": 36, "target": 72},
}


def rule(bars, ctx, p):
    if len(ctx.history) < p["history"] or len(bars) < 61:
        return []
    sample = ctx.history[-p["history"]:]
    if any(s.range <= 0 or len(s.moves) < 240 for s in sample):
        return []
    # Unsigned excursions identify proximity, not the sign of historical returns.
    occupation = median(
        100 * sum(m <= s.range / 10 for m in s.moves[60:240]) / 180
        for s in sample
    )
    if abs(occupation - p["occupation_pct"]) < 5:
        return []
    scale = median(s.range for s in sample)
    opening = _t(bars[0].open)
    revisited = False
    for i in range(60, min(270, len(bars))):
        move = _t(bars[i].close) - opening
        if abs(move) <= scale / 10:
            revisited = True
        if not revisited or abs(move) < max(24, scale * p["departure_pct"] / 100):
            continue
        side = (1 if move > 0 else -1) * (1 if occupation < p["occupation_pct"] else -1)
        return [Candidate(i, side, p["stop"], p["target"])]
    return []
