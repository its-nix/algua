"""Fade a high-participation impulse when urgent participation abruptly ends."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "shock_participation_cliff",
    "family": "reversion",
    "mechanism": "A finite urgent execution burst pays for immediacy. When volume collapses "
    "and price starts recovering, liquidity suppliers can unwind inventory at better prices; "
    "this requires high initial participation, unlike the rejected thin lunchtime shock.",
    "source": "original; temporary impact after completion of an urgent order",
    "params": {"shock_ticks": 20, "volume_pct": 200, "stop": 24, "target": 32},
}


def rule(bars, ctx, p):
    for j in range(32, min(330, len(bars))):
        i = j - 2
        shock = bars[i]
        move = _t(shock.close) - _t(bars[i - 1].close)
        base_volume = median(b.volume for b in bars[i - 30 : i])
        if abs(move) < p["shock_ticks"] or base_volume <= 0:
            continue
        if shock.volume * 100 < base_volume * p["volume_pct"]:
            continue
        # Two completed minutes must average less than half the burst's volume.
        if sum(b.volume for b in bars[i + 1 : j + 1]) >= shock.volume:
            continue
        side = 1 if move > 0 else -1
        recovery = side * (_t(shock.close) - _t(bars[j].close))
        if 4 <= recovery <= abs(move) // 2:
            return [Candidate(j, -side, p["stop"], p["target"])]
    return []
