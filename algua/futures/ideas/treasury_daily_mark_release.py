"""Temporary cross-asset hedges around the daily Treasury futures settlement mark."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "treasury_daily_mark_release",
    "family": "event",
    "mechanism": "Cross-asset desks marking Treasury futures at 14:00 CT may temporarily "
    "hedge portfolio risk in equity futures. A concentrated pre-mark equity move that "
    "starts reversing afterward may pay liquidity providers as those hedges are removed.",
    "source": "Original cross-asset conjecture; CME Treasury futures daily settlement "
    "procedures (14:00 CT mark). Distinct from Treasury issuance cash-settlement dates; "
    "no Treasury prices or signed hedge flow are available.",
    "params": {"impulse_min": 20, "release_min": 6, "stop": 28, "target": 44},
}


def rule(bars, ctx, p):
    if len(bars) <= 334:
        return []
    impulse = _t(bars[329].close) - _t(bars[319].close)
    earlier = abs(_t(bars[319].close) - _t(bars[309].close))
    if abs(impulse) < max(p["impulse_min"], earlier) or impulse == 0:
        return []
    side = 1 if impulse > 0 else -1
    release = -side * (_t(bars[334].close) - _t(bars[329].close))
    if p["release_min"] <= release < abs(impulse):
        return [Candidate(334, -side, p["stop"], p["target"])]
    return []
