"""Test a same-morning price concession after unusually rapid range consumption."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "early_range_budget_exhaustion",
    "family": "reversion",
    "mechanism": "Urgent opening risk transfers may consume most of a normal day's range "
    "before slower liquidity suppliers arrive. Fade the displaced edge after the first hour "
    "when that early range budget is exhausted; impatient opening traders would pay.",
    "source": "original; early range consumption, not a cooling multi-day volatility regime",
    "params": {"range_pct": 80, "stop": 40, "target": 72},
}


def rule(bars, ctx, p):
    if len(bars) < 60 or len(ctx.history) < 20:
        return []
    scale = median(s.range for s in ctx.history[-20:])
    high = max(_t(b.high) for b in bars[:60])
    low = min(_t(b.low) for b in bars[:60])
    width = high - low
    if scale <= 0 or width * 100 < p["range_pct"] * scale:
        return []
    close, opened = _t(bars[59].close), _t(bars[0].open)
    # One fixed decision: no hindsight selection of the day's eventual extreme.
    if close > opened and (close - low) * 4 >= width * 3:
        return [Candidate(59, -1, p["stop"], p["target"])]
    if close < opened and (high - close) * 4 >= width * 3:
        return [Candidate(59, 1, p["stop"], p["target"])]
    return []
