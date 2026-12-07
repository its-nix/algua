"""Late cash-auction routing may remove the urgency behind a futures price concession."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "closing_auction_substitution",
    "family": "reversion",
    "mechanism": "Benchmark executors can migrate residual cash orders to the closing "
    "auction rather than keep chasing futures. Rising turnover with a stalled late price "
    "concession may identify offsetting liquidity; supply that concession before the close.",
    "source": "original; auction-substitution proxy, no MOC feed. Related to impact "
    "saturation but the reason is deadline-specific venue substitution, not generic exhaustion; "
    "unlike closing anticipation crowding, no price reversal is required.",
    "params": {"push_min": 16, "stall_pct": 25, "stop": 28, "target": 40},
}


def rule(bars, ctx, p):
    if len(bars) <= 359:
        return []
    push = _t(bars[344].close) - _t(bars[329].close)
    if abs(push) < p["push_min"] or push == 0:
        return []
    extension = _t(bars[359].close) - _t(bars[344].close)
    first_volume = sum(b.volume for b in bars[330:345])
    second_volume = sum(b.volume for b in bars[345:360])
    if first_volume <= 0 or second_volume <= first_volume:
        return []
    if 100 * abs(extension) > p["stall_pct"] * abs(push):
        return []
    return [Candidate(359, -1 if push > 0 else 1, p["stop"], p["target"])]
