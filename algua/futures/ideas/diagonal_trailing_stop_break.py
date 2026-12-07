"""Break a moving trend support, without requiring a horizontal range escape."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "diagonal_trailing_stop_break",
    "family": "breakout",
    "mechanism": "Trend followers ratchet stops behind successive pullbacks. A break of the "
    "line joining rising lows or falling highs can force liquidation before the old "
    "horizontal range is broken; the desk trades that liquidation, not trend continuation.",
    "source": "original; causal block-extrema trendline proxy for trailing-stop clusters",
    "params": {"block": 15, "advance": 12, "buffer": 6, "stop": 28, "target": 64},
}


def rule(bars, ctx, p):
    n = p["block"]
    if n < 2:
        return []
    for end in range(3 * n, min(len(bars), 270), n):
        blocks = [bars[end - 3 * n:end - 2 * n],
                  bars[end - 2 * n:end - n], bars[end - n:end]]
        lows = [min(_t(b.low) for b in w) for w in blocks]
        highs = [max(_t(b.high) for b in w) for w in blocks]
        for i in range(end, min(end + n, len(bars), 300)):
            c = _t(bars[i].close)
            # Lines are frozen at end-1; no future pivot confirmation is used.
            elapsed = i - (end - 1)
            if all(lows[k] - lows[k - 1] >= p["advance"] for k in (1, 2)):
                line = lows[2] + (lows[2] - lows[1]) * elapsed / n
                if _t(bars[end - 1].close) >= lows[2] and c < line - p["buffer"]:
                    return [Candidate(i, -1, p["stop"], p["target"])]
            if all(highs[k - 1] - highs[k] >= p["advance"] for k in (1, 2)):
                line = highs[2] + (highs[2] - highs[1]) * elapsed / n
                if _t(bars[end - 1].close) <= highs[2] and c > line + p["buffer"]:
                    return [Candidate(i, 1, p["stop"], p["target"])]
    return []
