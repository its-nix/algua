"""Test a higher-moment hedge unwind on days with little net directional exposure."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "closing_skew_hedge_retirement",
    "family": "flow",
    "mechanism": "Intraday jump-insurance hedgers may retain directional protection after "
    "asymmetric jumps even when the index recovers. Retiring that short-lived protection "
    "near the close could pay a position opposite the day's signed cubic return exposure.",
    "source": "original; speculative higher-moment hedge proxy, not measured options flow. "
    "Unlike downside hedge unwind, includes upside skew and requires no large net day move.",
    "params": {"skew_pct": 35, "net_max": 32, "stop": 32, "target": 48},
}


def rule(bars, ctx, p):
    if len(bars) <= 339:
        return []
    moves = [_t(bars[i].close) - _t(bars[i - 1].close) for i in range(1, 340)]
    gross = sum(abs(x) ** 3 for x in moves)
    signed = sum(x ** 3 for x in moves)
    net = _t(bars[339].close) - _t(bars[0].open)
    if gross == 0 or signed == 0 or abs(net) > p["net_max"]:
        return []
    if 100 * abs(signed) < p["skew_pct"] * gross:
        return []
    return [Candidate(339, -1 if signed > 0 else 1, p["stop"], p["target"])]
