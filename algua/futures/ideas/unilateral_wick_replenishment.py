"""Repeated one-sided intraminute rejection identifies supported trend demand."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "unilateral_wick_replenishment",
    "family": "momentum",
    "mechanism": "A patient buyer repeatedly absorbs intraminute sell excursions (or a "
    "seller absorbs rallies), while the opposite side does not replenish. Impatient "
    "counterparties may pay progressively worse prices while that parent demand persists.",
    "source": "original; directional wick imbalance plus net progress, not bilateral "
    "wick fading, migrating block extrema, or a completed high-volume counterattack",
    "params": {"window": 40, "imbalance_pct": 68, "progress": 20, "stop": 36, "target": 96},
}


def rule(bars, ctx, p):
    n = p["window"]
    if n < 2:
        return []
    for end in range(n, min(len(bars), 240) + 1, 10):
        sample = bars[end - n:end]
        upper = lower = up_count = down_count = 0
        for b in sample:
            o, c = _t(b.open), _t(b.close)
            u, d = _t(b.high) - max(o, c), min(o, c) - _t(b.low)
            upper += u
            lower += d
            up_count += int(d > u)
            down_count += int(u > d)
        total = upper + lower
        move = _t(sample[-1].close) - _t(sample[0].open)
        if total <= 0 or abs(move) < p["progress"]:
            continue
        side = 1 if move > 0 else -1
        support = lower if side == 1 else upper
        count = up_count if side == 1 else down_count
        if 100 * support >= p["imbalance_pct"] * total and count * 2 > n:
            return [Candidate(end - 1, side, p["stop"], p["target"])]
    return []
