"""Small distributed innovations, explicitly excluding single-shock leadership."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "diffuse_information_drift",
    "family": "momentum",
    "mechanism": "Attention-constrained traders may underreact to information arriving in many "
    "small increments. Their delayed adjustment pays continuation of diffuse drift, rather "
    "than continuation of a salient volume shock or migrating range boundaries.",
    "source": "original; inspired by the limited-attention frog-in-the-pan hypothesis",
    "params": {"window": 40, "move": 24, "stop": 32, "target": 72},
}


def rule(bars, ctx, p):
    n = p["window"]
    for i in range(n, min(270, len(bars)), 10):
        changes = [_t(bars[j].close) - _t(bars[j - 1].close)
                   for j in range(i - n + 1, i + 1)]
        move = sum(changes)
        if abs(move) < p["move"]:
            continue
        side = 1 if move > 0 else -1
        # Broad sign agreement, but no one minute supplies a quarter of the move.
        if sum(side * x > 0 for x in changes) * 100 < 60 * n:
            continue
        if max(abs(x) for x in changes) * 4 > abs(move):
            continue
        return [Candidate(i, side, p["stop"], p["target"])]
    return []
