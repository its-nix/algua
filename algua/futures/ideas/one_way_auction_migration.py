"""Detect trend days through migrating auction floors/ceilings, not a price break."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "one_way_auction_migration",
    "family": "momentum",
    "mechanism": "Persistent execution programs can keep raising auction floors (lowering "
    "ceilings), denying passive counterparties a chance to flatten. Those counterparties' "
    "eventual inventory exits may extend an already one-way auction.",
    "source": "original; one-time-framing auction hypothesis, not opening-range breakout",
    "params": {"block": 20, "migration": 4, "stop": 36, "target": 96},
}


def rule(bars, ctx, p):
    n = p["block"]
    if n < 1:
        return []
    for end in range(3 * n, min(181, len(bars) + 1), n):
        blocks = [bars[end - 3 * n + k * n : end - 2 * n + k * n] for k in range(3)]
        lows = [min(_t(b.low) for b in block) for block in blocks]
        highs = [max(_t(b.high) for b in block) for block in blocks]
        close = _t(bars[end - 1].close)
        for side in (1, -1):
            edge = lows if side == 1 else highs
            advances = all(side * (edge[k] - edge[k - 1]) >= p["migration"] for k in (1, 2))
            midpoint = (highs[-1] + lows[-1]) / 2
            if advances and side * (close - midpoint) > 0:
                return [Candidate(end - 1, side, p["stop"], p["target"])]
    return []
