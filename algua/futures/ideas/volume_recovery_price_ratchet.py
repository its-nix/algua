"""A volume cycle that restores participation without restoring the old price."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "volume_recovery_price_ratchet",
    "family": "flow",
    "mechanism": "A price concession during temporarily low participation should disappear "
    "when liquidity returns. If restored turnover instead ratifies that concession, passive "
    "inventory providers may have to reprice and cover; follow the unrepaired displacement.",
    "source": "original; three-stage participation recovery test, not a low-volume breakout",
    "params": {"block": 15, "drought_pct": 65, "move": 24, "stop": 36, "target": 72},
}


def rule(bars, ctx, p):
    n = p["block"]
    if n < 2:
        return []
    for i in range(max(89, 3 * n - 1), min(300, len(bars)), n):
        before = bars[i - 3 * n + 1:i - 2 * n + 1]
        drought = bars[i - 2 * n + 1:i - n + 1]
        recovery = bars[i - n + 1:i + 1]
        vb = sum(b.volume for b in before)
        vd = sum(b.volume for b in drought)
        vr = sum(b.volume for b in recovery)
        if vb <= 0 or vd * 100 > vb * p["drought_pct"] or vr < vb:
            continue
        origin = _t(before[-1].close)
        move = _t(drought[-1].close) - origin
        if abs(move) < p["move"]:
            continue
        side = 1 if move > 0 else -1
        # Recovery must hold most of the concession and finish beyond the drought close.
        retained = min(side * (_t(b.close) - origin) for b in recovery)
        if retained < abs(move) / 2 or side * (_t(recovery[-1].close) - origin) < abs(move):
            continue
        return [Candidate(i, side, p["stop"], p["target"])]
    return []
