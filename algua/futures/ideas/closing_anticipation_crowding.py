"""Unwind of pre-positioning before the closing auction, not disclosure momentum."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "closing_anticipation_crowding",
    "family": "reversion",
    "mechanism": "Traders anticipating benchmark closing demand can crowd a late ramp. "
    "If the subsequent ten minutes erase a material part of it, their short remaining "
    "liquidation horizon may pay continuation of the unwind before the auction.",
    "source": "Original; a pre-disclosure positioning hypothesis, not a measured MOC "
    "imbalance. No claim that 14:30 CT is an exchange disclosure time.",
    "params": {"ramp_min": 24, "retrace_pct": 40, "stop": 28, "target": 48},
}


def rule(bars, ctx, p):
    if len(bars) <= 369:
        return []
    ramp = _t(bars[359].close) - _t(bars[329].close)
    if abs(ramp) < p["ramp_min"] or ramp == 0:
        return []
    side = 1 if ramp > 0 else -1
    retrace = -side * (_t(bars[369].close) - _t(bars[359].close))
    if retrace * 100 < p["retrace_pct"] * abs(ramp):
        return []
    # A complete reversal is no longer an unliquidated anticipation position.
    if retrace >= abs(ramp):
        return []
    return [Candidate(369, -side, p["stop"], p["target"])]
