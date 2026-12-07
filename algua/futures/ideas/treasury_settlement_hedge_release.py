"""A daily cross-asset settlement clock, not the European equity closing clock."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "treasury_settlement_hedge_release",
    "family": "event",
    "mechanism": "Cross-asset desks may temporarily hedge equity risk while completing "
    "Treasury futures settlement business. After the 14:00 CT settlement window, finite "
    "hedge pressure may unwind; this tests reversal of the immediately preceding MES move.",
    "source": "CME Group Treasury futures daily settlement procedures: 13:59:30-14:00 CT; "
    "original cross-asset hedge hypothesis, not a claim that Treasury flow is observed",
    "params": {"move": 20, "stop": 28, "target": 48},
}


def rule(bars, ctx, p):
    if len(bars) <= 332:
        return []
    # 329 ends at 14:00 CT; decide at 14:03 after three closed post-window minutes.
    move = _t(bars[329].close) - _t(bars[314].close)
    if abs(move) < p["move"]:
        return []
    side = 1 if move > 0 else -1
    response = side * (_t(bars[332].close) - _t(bars[329].close))
    if -abs(move) // 2 <= response < 0:
        return [Candidate(332, -side, p["stop"], p["target"])]
    return []
