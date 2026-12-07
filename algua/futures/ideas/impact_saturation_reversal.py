"""Increasing turnover buys progressively less directional displacement."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "impact_saturation_reversal",
    "family": "reversion",
    "mechanism": "An urgent executor paying increasing volume for shrinking price progress "
    "may be meeting newly elastic passive supply. Once a short counter-move confirms "
    "saturation, the desk fades the executor's accumulated impact as that supply replenishes.",
    "source": "original; rising-volume impact concavity, unlike shock participation cliff "
    "(falling volume) or repeated fixed-barrier tests; unsigned volume is only a proxy",
    "params": {"block": 10, "move_min": 12, "efficiency_pct": 50,
               "stop": 28, "target": 56},
}


def rule(bars, ctx, p):
    n = p["block"]
    if n < 2:
        return []
    for end in range(3 * n, min(len(bars), 280), n):
        blocks = [bars[end - 3 * n:end - 2 * n],
                  bars[end - 2 * n:end - n], bars[end - n:end]]
        moves = [_t(w[-1].close) - _t(w[0].open) for w in blocks]
        volumes = [sum(b.volume for b in w) for w in blocks]
        side = 1 if moves[0] > 0 else -1
        if min(volumes) <= 0 or side * moves[0] < p["move_min"]:
            continue
        if not all(side * m > 0 for m in moves):
            continue
        if not volumes[0] < volumes[1] < volumes[2]:
            continue
        if not abs(moves[0]) > abs(moves[1]) > abs(moves[2]):
            continue
        if 100 * abs(moves[2]) * volumes[0] > (
            p["efficiency_pct"] * abs(moves[0]) * volumes[2]
        ):
            continue
        anchor = _t(bars[end - 1].close)
        for i in range(end, min(end + n, len(bars), 300)):
            if side * (_t(bars[i].close) - anchor) <= -4:
                return [Candidate(i, -side, p["stop"], p["target"])]
    return []
