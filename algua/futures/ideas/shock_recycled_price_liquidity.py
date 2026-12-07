"""Separate urgent transfer at recently traded prices from new-price discovery."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "shock_recycled_price_liquidity",
    "family": "reversion",
    "mechanism": "A high-volume one-minute displacement entirely inside the immediately "
    "preceding bar's range transfers inventory at prices just auctioned, rather than "
    "discovering a new range. Recently active counterparties may replenish and collect "
    "the urgent trader's concession. No extreme sweep, old absorption anchor or repeated "
    "bilateral wick pattern is required.",
    "source": "original; nested-range shock as a recycled-liquidity proxy, not book evidence",
    "params": {"shock": 12, "volume_pct": 150, "stop": 24, "target": 32},
}


def rule(bars, ctx, p):
    for i in range(30, min(330, len(bars))):
        b, previous = bars[i], bars[i - 1]
        move = _t(b.close) - _t(previous.close)
        if abs(move) < p["shock"]:
            continue
        if b.high > previous.high or b.low < previous.low:
            continue
        typical = median(x.volume for x in bars[i - 30 : i])
        if typical > 0 and 100 * b.volume >= p["volume_pct"] * typical:
            return [Candidate(i, -1 if move > 0 else 1, p["stop"], p["target"])]
    return []
