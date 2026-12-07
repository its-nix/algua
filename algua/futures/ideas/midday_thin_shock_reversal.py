"""Fade a low-participation midday price shock only after partial recovery."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "midday_thin_shock_reversal",
    "family": "reversion",
    "mechanism": "An urgent order crossing thin lunchtime liquidity moves price without "
    "broad participation. Replenishing liquidity can reverse the displacement, paying a "
    "contrarian after recovery starts rather than fading a VWAP stretch.",
    "source": "original; low-volume transient-impact hypothesis",
    "params": {"shock_multiple": 4, "stop": 24, "target": 48},
}


def rule(bars, ctx, p):
    for i in range(150, min(270, len(bars) - 3)):
        previous = bars[i - 30 : i]
        typical_range = median(_t(b.high) - _t(b.low) for b in previous)
        typical_volume = median(b.volume for b in previous)
        b = bars[i]
        move = _t(b.close) - _t(b.open)
        if abs(move) < max(p["stop"], p["shock_multiple"] * typical_range):
            continue
        if not 0 < b.volume < typical_volume:
            continue
        side = 1 if move > 0 else -1
        for j in range(i + 1, i + 4):
            recovery = side * (_t(b.close) - _t(bars[j].close))
            if recovery > abs(move) // 2:
                break  # most of the proposed opportunity is already gone
            if recovery >= abs(move) // 4:
                return [Candidate(j, -side, p["stop"], p["target"])]
    return []
