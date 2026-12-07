"""Trade escape only after a two-sided round-grid residence, not any grid crossing."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "lunch_pin_symmetry_release",
    "family": "breakout",
    "mechanism": "Two-sided residence near a five-point grid may proxy offsetting hedge supply. "
    "When that symmetry breaks, replenishment may have ceased and hedgers pay for escape. "
    "Unlike round_number_stop_cascade, a crossing alone is insufficient; unlike "
    "closing_strike_residence, this trades departure rather than attraction to a presumed strike.",
    "source": "original; price-grid hedge-release conjecture, options positions unobserved",
    "params": {"escape": 16, "stop": 28, "target": 56},
}


def rule(bars, ctx, p):
    for start in range(150, min(240, len(bars)), 30):
        if start + 19 >= len(bars):
            break
        observed = [_t(b.close) for b in bars[start:start + 20]]
        anchor = ((observed[0] + 10) // 20) * 20
        near = sum(abs(c - anchor) <= 8 for c in observed)
        above = sum(c > anchor for c in observed)
        below = sum(c < anchor for c in observed)
        if near < 14 or min(above, below) < 5:
            continue
        for i in range(start + 20, min(start + 30, 270, len(bars))):
            distance = _t(bars[i].close) - anchor
            if abs(distance) >= p["escape"]:
                return [Candidate(i, 1 if distance > 0 else -1, p["stop"], p["target"])]
    return []
