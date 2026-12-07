"""Expansion, rather than compression, can exhaust two-sided risk capacity."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "widening_auction_final_escape",
    "family": "breakout",
    "mechanism": "Successive higher highs and lower lows can stop out both sides and shrink "
    "liquidity providers' risk capacity. A subsequent escape may be paid for by dealers "
    "withdrawing rather than by inventory trapped in a compressed box.",
    "source": "original; widening-auction risk-capacity hypothesis, not measured dealer risk",
    "params": {"block": 20, "extension": 8, "stop": 36, "target": 80},
}


def rule(bars, ctx, p):
    n = p["block"]
    if n < 2:
        return []
    for end in range(3 * n, min(len(bars), 270), n):
        windows = [bars[end - 3 * n:end - 2 * n],
                   bars[end - 2 * n:end - n], bars[end - n:end]]
        highs = [max(_t(b.high) for b in w) for w in windows]
        lows = [min(_t(b.low) for b in w) for w in windows]
        if not all(highs[k] >= highs[k - 1] + p["extension"]
                   and lows[k] <= lows[k - 1] - p["extension"] for k in (1, 2)):
            continue
        for i in range(end, min(end + n, len(bars), 300)):
            c = _t(bars[i].close)
            side = 1 if c > highs[-1] else -1 if c < lows[-1] else 0
            if side:
                return [Candidate(i, side, p["stop"], p["target"])]
    return []
