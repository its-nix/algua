"""Test a shock crossing a benchmark demand boundary, not a VWAP stretch."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "shock_benchmark_side_switch",
    "family": "reversion",
    "mechanism": "An urgent trade crossing session VWAP may activate opposite-side "
    "benchmark limit orders: buyers below VWAP and sellers above it. Those patient orders "
    "may reverse the final part of the shock, making the urgent boundary crosser pay. "
    "This tests a demand polarity switch, not calm-regime distance from VWAP.",
    "source": "original; benchmark execution hypothesis, no observed parent orders",
    "params": {"shock": 16, "volume_pct": 150, "stop": 24, "target": 28},
}


def rule(bars, ctx, p):
    pv = volume = 0
    for i, b in enumerate(bars[:330]):
        close = _t(b.close)
        # Freeze the benchmark before the shock; its own volume cannot create a crossing.
        if i >= 30 and volume > 0:
            benchmark = pv / (3 * volume)
            previous = _t(bars[i - 1].close)
            move = close - previous
            typical = median(x.volume for x in bars[i - 30 : i])
            crossing = (previous - benchmark) * (close - benchmark) < 0
            if crossing and abs(move) >= p["shock"] and typical > 0:
                if 100 * b.volume >= p["volume_pct"] * typical:
                    return [Candidate(i, -1 if move > 0 else 1, p["stop"], p["target"])]
        pv += (_t(b.high) + _t(b.low) + close) * b.volume
        volume += b.volume
    return []
