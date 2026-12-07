"""Fade a block move only after observed multi-minute inventory oscillation."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "lunch_inventory_cycle_reversal",
    "family": "reversion",
    "mechanism": "Alternating inventory transfers can make liquidity takers repeatedly pay "
    "temporary concessions during lunch. Fade a new displacement only when earlier five-minute "
    "returns show negative serial covariance, not merely a quiet regime or a VWAP stretch.",
    "source": "original; inventory-cycle hypothesis, not observed dealer inventory",
    "params": {"move": 12, "stop": 28, "target": 40},
}


def rule(bars, ctx, p):
    for i in range(154, min(270, len(bars)), 5):
        # Six completed blocks BEFORE the signal block select the inventory regime.
        ends = list(range(i - 30, i, 5))
        returns = [_t(bars[j].close) - _t(bars[j - 4].open) for j in ends]
        mean = sum(returns) / len(returns)
        centered = [r - mean for r in returns]
        variance = sum(r * r for r in centered)
        covariance = sum(a * b for a, b in zip(centered, centered[1:], strict=False))
        move = _t(bars[i].close) - _t(bars[i - 4].open)
        if variance > 0 and covariance < -variance / 3 and abs(move) >= p["move"]:
            return [Candidate(i, -1 if move > 0 else 1, p["stop"], p["target"])]
    return []
