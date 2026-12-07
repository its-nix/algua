"""Use overnight displacement as uncertainty, not as a directional forecast."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "overnight_uncertainty_release",
    "family": "volatility",
    "mechanism": "A material overnight repricing can leave liquidity suppliers uncertain about "
    "cash fair value. After a compact cash auction, their withdrawal on resolution may amplify "
    "either direction; the overnight sign is deliberately discarded.",
    "source": "original; uncertainty-release hypothesis. Unlike NR7 or plain opening-range "
    "breakout, selection requires overnight displacement larger than the cash auction width, "
    "not a narrow preceding day. This remains an adjacent breakout hypothesis, not measured depth.",
    "params": {"gap_pct": 30, "auction": 30, "stop": 40, "target": 96},
}


def rule(bars, ctx, p):
    n = p["auction"]
    if n < 2 or len(bars) <= n or ctx.prior_close is None or len(ctx.history) < 20:
        return []
    scale = median(s.range for s in ctx.history[-20:])
    gap = abs(_t(bars[0].open) - ctx.prior_close)
    if scale <= 0 or gap * 100 < p["gap_pct"] * scale:
        return []
    high = max(_t(b.high) for b in bars[:n])
    low = min(_t(b.low) for b in bars[:n])
    if high - low >= gap:
        return []
    for i in range(n, min(150, len(bars))):
        close = _t(bars[i].close)
        if close > high or close < low:
            return [Candidate(i, 1 if close > high else -1, p["stop"], p["target"])]
    return []
