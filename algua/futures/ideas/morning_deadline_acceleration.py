"""Joint acceleration of participation and displacement proxies an urgent deadline."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "morning_deadline_acceleration",
    "family": "flow",
    "mechanism": "Execution programs behind a morning deadline may increase aggression "
    "convexly rather than maintain a steady participation rate. Follow joint acceleration "
    "in volume and signed displacement; unlike diffuse drift or a single shock, this requires "
    "a changing execution rate across three blocks, not just persistent direction.",
    "source": "original; deadline execution conjecture without parent-order observations",
    "params": {"increment": 4, "stop": 36, "target": 72},
}


def rule(bars, ctx, p):
    for i in range(74, min(150, len(bars)), 15):
        blocks = [bars[j - 14:j + 1] for j in (i - 30, i - 15, i)]
        moves = [_t(b[-1].close) - _t(b[0].open) for b in blocks]
        volumes = [sum(bar.volume for bar in b) for b in blocks]
        if moves[0] == 0:
            continue
        side = 1 if moves[0] > 0 else -1
        signed = [side * move for move in moves]
        if not (0 < volumes[0] < volumes[1] < volumes[2]):
            continue
        if (
            signed[1] - signed[0] >= p["increment"]
            and signed[2] - signed[1] >= p["increment"]
            and volumes[2] - volumes[1] > volumes[1] - volumes[0]
        ):
            return [Candidate(i, side, p["stop"], p["target"])]
    return []
