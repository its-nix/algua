"""Supply liquidity when successive opening execution waves alternate."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "opening_inventory_recycling",
    "family": "reversion",
    "mechanism": "Opposing opening execution programs can repeatedly transfer inventory "
    "rather than discover a new price. After three substantial alternating waves, fade "
    "the last wave while it remains inside the established auction; urgent executors pay.",
    "source": "original; unlike two_sided_auction_escape this supplies liquidity inside "
    "balance, never follows its breakout; no initial impulse retracement or VWAP stretch",
    "params": {"wave": 12, "stop": 32, "target": 48},
}


def rule(bars, ctx, p):
    if len(bars) < 30:
        return []
    points = [_t(bars[0].open)] + [_t(bars[i].close) for i in (9, 19, 29)]
    moves = [points[j + 1] - points[j] for j in range(3)]
    if any(abs(x) < p["wave"] for x in moves):
        return []
    if moves[0] * moves[1] >= 0 or moves[1] * moves[2] >= 0:
        return []
    high = max(_t(b.high) for b in bars[:20])
    low = min(_t(b.low) for b in bars[:20])
    if not low < points[-1] < high:
        return []
    return [Candidate(29, -1 if moves[-1] > 0 else 1, p["stop"], p["target"])]
