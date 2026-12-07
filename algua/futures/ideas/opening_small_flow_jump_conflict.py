"""Trade distributed small flow only when large prints point the other way."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "opening_small_flow_jump_conflict",
    "family": "flow",
    "mechanism": "Patient opening parent orders can be masked by a few large opposing "
    "liquidity transfers. If small moves continue on both sides of those transfers, the "
    "unfinished parent may outlast the episodic hedge demand and pay the desk.",
    "source": "original; mandatory disagreement between total and trimmed returns excludes "
    "diffuse_information_drift's same-direction diffuse trend; unlike isolated jump fading "
    "this requires opposing small-flow persistence before and after the largest move",
    "params": {"small_move": 12, "stop": 32, "target": 64},
}


def rule(bars, ctx, p):
    for i in range(29, min(60, len(bars)), 5):
        changes = [_t(bars[j].close) - _t(bars[j - 1].close)
                   for j in range(i - 28, i + 1)]
        ranked = sorted(range(len(changes)), key=lambda j: abs(changes[j]))
        retained = set(ranked[:3 * len(changes) // 4])
        small = sum(changes[j] for j in retained)
        if abs(small) < p["small_move"] or small * sum(changes) >= 0:
            continue
        largest = ranked[-1]
        before = sum(changes[j] for j in retained if j < largest)
        after = sum(changes[j] for j in retained if j > largest)
        if before * small <= 0 or after * small <= 0:
            continue
        return [Candidate(i, 1 if small > 0 else -1, p["stop"], p["target"])]
    return []
