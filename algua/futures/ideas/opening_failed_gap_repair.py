"""Trade against a failed attempt to restore the previous cash valuation."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "opening_failed_gap_repair",
    "family": "flow",
    "mechanism": "Gap-faders try to restore yesterday's close but fail after touching it. "
    "Their liquidation joins overnight repricing; trade away from yesterday, not a gap fade "
    "or an unconditional opening-range breakout.",
    "source": "original; failed prior-close repair hypothesis",
    "params": {"gap_min": 32, "rejection": 16, "stop": 24, "target": 64},
}


def rule(bars, ctx, p):
    if not bars or ctx.prior_close is None:
        return []
    prior = ctx.prior_close
    gap = _t(bars[0].open) - prior
    if abs(gap) < p["gap_min"]:
        return []
    side = 1 if gap > 0 else -1
    touched = None
    for i in range(min(60, len(bars))):
        b = bars[i]
        if touched is None:
            if _t(b.low) <= prior <= _t(b.high):
                touched = i
            continue
        distance = side * (_t(b.close) - prior)
        if distance < -p["rejection"]:
            return []  # acceptance on the other side invalidates the hypothesis
        if i - touched > 10:
            return []
        if distance >= p["rejection"]:
            return [Candidate(i, side, p["stop"], p["target"])]
    return []
