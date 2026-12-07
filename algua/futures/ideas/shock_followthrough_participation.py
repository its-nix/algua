"""Competing explanation: a volume shock recruits persistent informed flow."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "shock_followthrough_participation",
    "family": "momentum",
    "mechanism": "An information-driven impulse recruits additional urgent traders rather "
    "than exhausting a finite order. Sustained elevated participation and retention of "
    "the impulse force adversely positioned liquidity suppliers to cover, paying "
    "continuation. Unlike calm_information_step, no prior-day calm regime is assumed.",
    "source": "original; competing permanent-impact hypothesis for high-volume shocks",
    "params": {"shock_ticks": 20, "retain_pct": 75, "stop": 28, "target": 56},
}


def rule(bars, ctx, p):
    for j in range(33, min(330, len(bars))):
        i = j - 3
        base = median(b.volume for b in bars[i - 30 : i])
        origin = _t(bars[i - 1].close)
        move = _t(bars[i].close) - origin
        if abs(move) < p["shock_ticks"] or base <= 0 or bars[i].volume < 2 * base:
            continue
        side = 1 if move > 0 else -1
        follow = bars[i + 1 : j + 1]
        if sum(b.volume for b in follow) < 4 * base:
            continue
        if any(side * (_t(b.close) - origin) * 100 < abs(move) * p["retain_pct"]
               for b in follow):
            continue
        if side * (_t(bars[j].close) - _t(bars[i].close)) > 0:
            return [Candidate(j, side, p["stop"], p["target"])]
    return []
