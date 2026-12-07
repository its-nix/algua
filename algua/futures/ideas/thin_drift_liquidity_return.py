"""Fade a gradual low-turnover quote drift only when participation returns."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "thin_drift_liquidity_return",
    "family": "flow",
    "mechanism": "During a participation drought, dealers may walk quotes to ration inventory "
    "without a large information-bearing trade. Returning liquidity that opposes a gradual "
    "drift can remove that concession, paying a fade rather than a thin-market breakout.",
    "source": "original; gradual drought then observed participation return, unlike "
    "midday thin shock reversal or thin participation escape; no quote data available",
    "params": {"block": 20, "volume_pct": 70, "drift_min": 20,
               "stop": 28, "target": 64},
}


def rule(bars, ctx, p):
    n = p["block"]
    if n < 5:
        return []
    for end in range(max(90, 2 * n), min(len(bars), 280), n):
        old, drift = bars[end - 2 * n:end - n], bars[end - n:end]
        old_v, drift_v = sum(b.volume for b in old), sum(b.volume for b in drift)
        move = _t(drift[-1].close) - _t(drift[0].open)
        if old_v <= 0 or drift_v <= 0 or 100 * drift_v > p["volume_pct"] * old_v:
            continue
        if abs(move) < p["drift_min"]:
            continue
        # Exclude an isolated jump; this hypothesis requires distributed quote drift.
        if max(abs(_t(b.close) - _t(b.open)) for b in drift) * 2 > abs(move):
            continue
        side = 1 if move > 0 else -1
        for i in range(end + 4, min(end + n, len(bars), 300)):
            returning = bars[i - 4:i + 1]
            if sum(b.volume for b in returning) * n < old_v * 5:
                continue
            counter = _t(returning[-1].close) - _t(returning[0].open)
            if side * counter <= -4:
                return [Candidate(i, -side, p["stop"], p["target"])]
    return []
