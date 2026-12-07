"""Prior directional auction toxicity may leave next-open quotes overly defensive."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "post_trend_quote_concession",
    "family": "reversion",
    "mechanism": "After a nearly one-way prior cash auction, liquidity suppliers may "
    "overestimate adverse selection at the next open and demand excessive price concessions. "
    "Fade the new opening displacement regardless of its direction, testing toxicity memory "
    "rather than continuation or a volatility-level regime.",
    "source": "original; prior close/open displacement as a share of prior range, "
    "not multi-day momentum or cooling-range reversion",
    "params": {"directional_pct": 75, "move_min": 20, "stop": 36, "target": 64},
}


def rule(bars, ctx, p):
    if len(bars) < 30 or not ctx.history:
        return []
    prior = ctx.history[-1]
    if not prior.moves or prior.range <= 0:
        return []
    if prior.moves[-1] * 100 < prior.range * p["directional_pct"]:
        return []
    move = _t(bars[29].close) - _t(bars[0].open)
    if abs(move) < p["move_min"]:
        return []
    return [Candidate(29, -1 if move > 0 else 1, p["stop"], p["target"])]
