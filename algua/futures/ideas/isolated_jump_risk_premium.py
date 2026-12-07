"""Supply liquidity immediately after a jump dominates recent quadratic variation."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "isolated_jump_risk_premium",
    "family": "reversion",
    "mechanism": "An isolated discontinuous execution demand can temporarily overwhelm "
    "standing liquidity without persistent information flow. The desk supplies immediacy "
    "against a jump dominating recent squared returns, without waiting for volume decay "
    "or a failed retest; genuinely informative jumps are the principal adverse selection.",
    "source": "original; jump-concentration proxy for temporary liquidity risk",
    "params": {"shock_ticks": 20, "share_pct": 60, "stop": 28, "target": 32},
}


def rule(bars, ctx, p):
    for i in range(30, min(330, len(bars))):
        move = _t(bars[i].close) - _t(bars[i - 1].close)
        if abs(move) < p["shock_ticks"]:
            continue
        variance = sum(
            (_t(bars[j].close) - _t(bars[j - 1].close)) ** 2
            for j in range(i - 19, i + 1)
        )
        if variance > 0 and 100 * move * move >= p["share_pct"] * variance:
            return [Candidate(i, -1 if move > 0 else 1, p["stop"], p["target"])]
    return []
