"""Fade a cash-opening impulse after immediate partial retracement."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "opening_auction_concession",
    "family": "reversion",
    "mechanism": "Price-insensitive cash opening-auction orders can temporarily displace "
    "the futures hedge. An immediate partial retracement of the first three-minute impulse "
    "suggests the auction concession is dissipating; provide liquidity against that impulse.",
    "source": "original; cash-auction spillover proxy. Unlike opening_effort_absorption "
    "this requires immediate reversal, not rising-volume absorption and a later range break; "
    "unlike local_stop_sweep_reclaim there is no pre-existing boundary or stop sweep.",
    "params": {"impulse": 24, "retrace_pct": 25, "stop": 32, "target": 64},
}


def rule(bars, ctx, p):
    if len(bars) < 5:
        return []
    opening = _t(bars[0].open)
    move = _t(bars[2].close) - opening
    if move == 0 or abs(move) < p["impulse"]:
        return []
    side = 1 if move > 0 else -1
    retreat = side * (_t(bars[2].close) - _t(bars[4].close))
    if retreat * 100 < p["retrace_pct"] * abs(move) or retreat >= abs(move):
        return []
    return [Candidate(4, -side, p["stop"], p["target"])]
