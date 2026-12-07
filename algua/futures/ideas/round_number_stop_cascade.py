"""First midday crossing of a 25-index-point grid after a one-sided approach."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "round_number_stop_cascade",
    "family": "breakout",
    "mechanism": "Stops clustered beyond salient round index levels become market orders "
    "when crossed. A first crossing after a sustained one-sided approach may trigger "
    "follow-on forced orders, paying continuation before that stop inventory is exhausted.",
    "source": "Original MES transfer of the stop-clustering mechanism in Osler (2003), "
    "Currency Orders and Exchange Rate Dynamics; 25-point grid is a hypothesis, not evidence.",
    "params": {"approach_minutes": 15, "stop": 20, "target": 36},
}


def rule(bars, ctx, p):
    span = p["approach_minutes"]
    if span < 1:
        return []
    # 100 ticks = 25 index points; fixed economic grid, not a volatility-fit spacing.
    for i in range(max(90, span), min(300, len(bars))):
        before, close = _t(bars[i - 1].close), _t(bars[i].close)
        level = (before // 100 + 1) * 100
        if before < level < close:
            if max(_t(b.high) for b in bars[i - span:i]) < level:
                return [Candidate(i, 1, p["stop"], p["target"])]
        level = ((before - 1) // 100) * 100
        if close < level < before:
            if min(_t(b.low) for b in bars[i - span:i]) > level:
                return [Candidate(i, -1, p["stop"], p["target"])]
    return []
