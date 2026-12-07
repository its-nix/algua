"""Repeated recrossing, rather than a gap, identifies an active prior-mark anchor."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "prior_mark_recross_anchor",
    "family": "reversion",
    "mechanism": "Benchmark-sensitive inventory traders may repeatedly restore prices near "
    "the previous cash mark. After several substantial recrossings establish that anchor, "
    "a fresh excursion offers compensation for supplying liquidity back toward it.",
    "source": "original; repeated hysteretic crossings establish a fixed prior-mark anchor; "
    "not an overnight gap fade, session VWAP stretch, or round-number stop breakout",
    "params": {"crossings": 4, "deadband": 8, "stretch": 32, "stop": 40},
}


def rule(bars, ctx, p):
    if ctx.prior_close is None:
        return []
    state = count = 0
    for i, bar in enumerate(bars[:300]):
        dev = _t(bar.close) - ctx.prior_close
        side = 1 if dev >= p["deadband"] else -1 if dev <= -p["deadband"] else 0
        if side and side != state:
            if state:
                count += 1
            state = side
        if i >= 60 and count >= p["crossings"] and abs(dev) >= p["stretch"]:
            return [Candidate(i, -1 if dev > 0 else 1, p["stop"], abs(dev))]
    return []
