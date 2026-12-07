"""Concentrated, not broadly distributed, opening turnover may be a temporary cross."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "opening_volume_concentration_unwind",
    "family": "reversion",
    "mechanism": "A single minute dominating opening turnover may reflect a finite "
    "portfolio transfer rather than persistent information trading. Once that transfer "
    "finishes, intermediaries can unwind its directional price concession.",
    "source": "original; time concentration of opening volume, not isolated return "
    "jumps, high-volume node flips, or a post-shock participation cliff; no trade-sign data",
    "params": {"window": 30, "share_pct": 20, "move": 24, "stop": 36, "target": 64},
}


def rule(bars, ctx, p):
    n = p["window"]
    if n < 2 or len(bars) < n:
        return []
    sample = bars[:n]
    total = sum(b.volume for b in sample)
    if total <= 0:
        return []
    peak = max(range(n), key=lambda k: sample[k].volume)
    if 100 * sample[peak].volume < p["share_pct"] * total or peak >= n // 2:
        return []
    move = _t(sample[-1].close) - _t(sample[0].open)
    if abs(move) < p["move"]:
        return []
    return [Candidate(n - 1, -1 if move > 0 else 1, p["stop"], p["target"])]
