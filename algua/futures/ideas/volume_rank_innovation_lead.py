"""High-participation innovations masked by contrary low-participation returns."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "volume_rank_innovation_lead",
    "family": "momentum",
    "mechanism": "Information-bearing participants may move prices during busy minutes while "
    "uninformed inventory recycling offsets them during quiet minutes. Delayed incorporation "
    "of the busy-minute innovations could pay the desk even without an aggregate trend.",
    "source": "original; volume-ranked return leadership, not volume-weighted price levels",
    "params": {"innovation": 24, "stop": 36, "target": 72},
}


def rule(bars, ctx, p):
    for i in range(89, min(271, len(bars)), 30):
        indices = list(range(i - 59, i + 1))
        # Ranking uses only the completed sixty-minute observation window.
        leaders = set(sorted(indices, key=lambda j: (bars[j].volume, j))[-15:])
        busy = quiet = 0
        for j in indices:
            move = _t(bars[j].close) - _t(bars[j - 1].close)
            if j in leaders:
                busy += move
            else:
                quiet += move
        if abs(busy) < p["innovation"] or busy * quiet >= 0:
            continue
        # Quiet flow offsets at least half the busy innovations, but not twice as much.
        if not abs(busy) <= 2 * abs(quiet) <= 4 * abs(busy):
            continue
        return [Candidate(i, 1 if busy > 0 else -1, p["stop"], p["target"])]
    return []
