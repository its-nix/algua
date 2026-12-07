"""A stalled recent execution wave resumes against a closing completion deadline."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "closing_participation_debt",
    "family": "flow",
    "mechanism": "Participation-limited execution programs may fall behind when market "
    "volume drops after a directional execution wave. A renewed same-side volume wave "
    "near the close may reveal catch-up demand whose deadline pays continuation.",
    "source": "Original execution-backlog proxy; no parent-order schedule is observed. "
    "Not morning-return momentum: requires a recent volume drought and volume restart.",
    "params": {"wave_min": 16, "drought_pct": 65, "stop": 32, "target": 56},
}


def rule(bars, ctx, p):
    if len(bars) <= 349:
        return []
    wave = bars[300:320]
    drought = bars[320:340]
    restart = bars[340:350]
    move = _t(wave[-1].close) - _t(wave[0].open)
    wave_volume = sum(b.volume for b in wave)
    dry_volume = sum(b.volume for b in drought)
    new_volume = sum(b.volume for b in restart)
    if wave_volume <= 0 or dry_volume <= 0 or abs(move) < p["wave_min"] or move == 0:
        return []
    if 100 * dry_volume > p["drought_pct"] * wave_volume:
        return []
    side = 1 if move > 0 else -1
    # Mean minute volume must recover to the original wave, not merely exceed the trough.
    if 2 * new_volume < wave_volume:
        return []
    restart_move = side * (_t(restart[-1].close) - _t(restart[0].open))
    if restart_move >= p["wave_min"]:
        return [Candidate(349, side, p["stop"], p["target"])]
    return []
