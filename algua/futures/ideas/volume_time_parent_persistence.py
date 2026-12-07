"""Detect participation-rate execution in equal-volume, not equal-time, blocks."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "volume_time_parent_persistence",
    "family": "flow",
    "mechanism": "A participation-rate parent order consumes similar market-volume shares "
    "rather than trading at fixed clock boundaries. Repeated same-direction displacement "
    "per volume block may reveal its unfinished demand despite changing execution speed.",
    "source": "original; endogenous volume-time persistence, unlike half-hour pulse timing",
    "params": {"blocks": 4, "move_min": 8, "stop": 32, "target": 64},
}


def rule(bars, ctx, p):
    if len(bars) < 31:
        return []
    quota = sum(b.volume for b in bars[:30]) / 3
    if quota <= 0:
        return []
    volume = 0
    origin = _t(bars[30].open)
    directions = []
    for i in range(30, min(270, len(bars))):
        volume += bars[i].volume
        if volume < quota:
            continue
        move = _t(bars[i].close) - origin
        directions.append(1 if move >= p["move_min"] else -1 if move <= -p["move_min"] else 0)
        recent = directions[-p["blocks"] :]
        if len(recent) == p["blocks"] and abs(sum(recent)) == p["blocks"]:
            return [Candidate(i, recent[0], p["stop"], p["target"])]
        # A bar is never split into invented intraminute executions.
        volume, origin = 0, _t(bars[i].close)
    return []
