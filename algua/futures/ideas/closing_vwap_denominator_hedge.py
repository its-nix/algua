"""A moving benchmark can change a benchmark hedge even without a new price trend."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "closing_vwap_denominator_hedge",
    "family": "flow",
    "mechanism": "Intermediaries short VWAP-versus-close execution guarantees may reduce "
    "their benchmark hedge as late turnover mechanically pulls VWAP toward a stationary "
    "price. Their hedge unwind is hypothesized to move price toward the old benchmark.",
    "source": "original; benchmark-hedge hypothesis, not observed dealer positions. "
    "Unlike calm-regime VWAP reversion, requires benchmark migration without price migration.",
    "params": {"migration": 4, "flat_band": 12, "stop": 28, "target": 40},
}


def rule(bars, ctx, p):
    if len(bars) <= 349:
        return []
    early = bars[:330]
    late = bars[330:350]
    v0 = sum(b.volume for b in early)
    v1 = sum(b.volume for b in late)
    if min(v0, v1) <= 0:
        return []
    pv0 = sum((_t(b.high) + _t(b.low) + _t(b.close)) * b.volume for b in early)
    pv1 = sum((_t(b.high) + _t(b.low) + _t(b.close)) * b.volume for b in late)
    old = pv0 / (3 * v0)
    new = (pv0 + pv1) / (3 * (v0 + v1))
    price = _t(bars[349].close)
    if abs(price - _t(bars[329].close)) > p["flat_band"]:
        return []
    if abs(new - old) < p["migration"] or (price - new) * (new - old) <= 0:
        return []
    room = int(abs(price - new))
    if room < p["target"] // 2:
        return []
    return [Candidate(349, -1 if new > old else 1, p["stop"], min(room, p["target"]))]
