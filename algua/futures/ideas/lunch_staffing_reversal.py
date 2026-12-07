"""Test a clock-driven replenishment of liquidity, without a volume shock."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "lunch_staffing_reversal",
    "family": "reversion",
    "mechanism": "Liquidity suppliers reducing risk over lunch may let modest execution "
    "orders push futures against the morning repricing. Returning staffed desks can "
    "arbitrage this concession; fade the opposing lunch move at 13:00 CT.",
    "source": "original; fixed-clock liquidity-capacity hypothesis. Unlike "
    "midday_thin_shock_reversal no isolated shock is required, and unlike "
    "quiet_counterflow_resumption no price-resumption or low-volume confirmation is used",
    "params": {"move": 24, "stop": 36, "target": 64},
}


def rule(bars, ctx, p):
    if len(bars) < 270:
        return []
    morning = _t(bars[179].close) - _t(bars[0].open)
    lunch = _t(bars[269].close) - _t(bars[179].close)
    if abs(morning) < p["move"] or abs(lunch) < p["move"] or morning * lunch >= 0:
        return []
    return [Candidate(269, -1 if lunch > 0 else 1, p["stop"], p["target"])]
