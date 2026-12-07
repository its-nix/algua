"""A missing previously recurrent execution pulse signals parent-order completion."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "lunch_missing_execution_pulse",
    "family": "flow",
    "mechanism": "A clock-sliced parent order can leave temporary price impact after it finishes. "
    "Fade its surviving displacement when an expected quarter-hour volume pulse disappears; "
    "unlike repeated_clock_slice_pressure this trades termination, not another same-side slice.",
    "source": "original; clock-conditioned missing-flow hypothesis",
    "params": {"displacement": 16, "stop": 32, "target": 48},
}


def rule(bars, ctx, p):
    # First three minutes after quarter-hour boundaries, all observed before deciding.
    for i in range(152, min(270, len(bars)), 15):
        past = [bars[j - 2:j + 1] for j in (i - 30, i - 15)]
        volumes = [sum(b.volume for b in block) for block in past]
        moves = [_t(block[-1].close) - _t(block[0].open) for block in past]
        if min(volumes) <= 0 or moves[0] * moves[1] <= 0:
            continue
        # Establish actual clock concentration, not simply two directional bars.
        off_clock = sum(b.volume for b in bars[i - 14:i - 2])
        if min(volumes) * 4 <= off_clock:
            continue
        now = sum(b.volume for b in bars[i - 2:i + 1])
        if now * 2 >= min(volumes):
            continue
        side = 1 if moves[0] > 0 else -1
        displacement = side * (_t(bars[i].close) - _t(past[0][0].open))
        if displacement >= p["displacement"]:
            return [Candidate(i, -side, p["stop"], p["target"])]
    return []
