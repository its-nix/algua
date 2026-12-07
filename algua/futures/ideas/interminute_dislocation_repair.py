"""Fade a discontinuous quote reset after the first closed minute starts repair."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "interminute_dislocation_repair",
    "family": "reversion",
    "mechanism": "Temporary withdrawal of liquidity can make the next minute open well "
    "away from the last trade. If that minute closes back through the gap midpoint, "
    "liquidity replenishment may unwind the dislocation at the urgent initiator's expense.",
    "source": "original; intraday open/previous-close discontinuity, not overnight gap fade",
    "params": {"gap_min": 8, "gap_multiple": 4, "stop": 24, "target": 40},
}


def rule(bars, ctx, p):
    for i in range(30, min(300, len(bars))):
        typical = median(
            abs(_t(bars[j].open) - _t(bars[j - 1].close))
            for j in range(i - 29, i)
        )
        previous, opening = _t(bars[i - 1].close), _t(bars[i].open)
        gap = opening - previous
        if abs(gap) < max(p["gap_min"], p["gap_multiple"] * max(1, typical)):
            continue
        sign = 1 if gap > 0 else -1
        close = _t(bars[i].close)
        repair = sign * (opening - close)
        if abs(gap) / 2 <= repair < abs(gap):
            return [Candidate(i, -sign, p["stop"], p["target"])]
    return []
