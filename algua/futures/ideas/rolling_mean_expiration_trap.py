"""Fade a technical crossover caused by deleting old prices, not by new buying."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "rolling_mean_expiration_trap",
    "family": "flow",
    "mechanism": "Price-versus-moving-average followers may trade a crossover caused "
    "mostly by an old observation leaving the average. Fade that mechanically generated "
    "signal when the actual price moved against the apparent breakout: late technical "
    "followers, rather than informed new demand, are the hypothesized paying cohort.",
    "source": "original; finite-window crossover artifact, not VWAP inventory migration",
    "params": {"window": 30, "expiration_ticks": 24, "stop": 24, "target": 36},
}


def rule(bars, ctx, p):
    n = p["window"]
    if n < 2:
        return []
    for i in range(n, min(330, len(bars))):
        old_sum = sum(_t(b.close) for b in bars[i - n : i])
        close = _t(bars[i].close)
        previous = _t(bars[i - 1].close)
        expired = _t(bars[i - n].close)
        new_sum = old_sum - expired + close
        old_gap = n * previous - old_sum
        new_gap = n * close - new_sum
        if abs(expired - close) < p["expiration_ticks"]:
            continue
        if old_gap < 0 < new_gap and close <= previous:
            return [Candidate(i, -1, p["stop"], p["target"])]
        if old_gap > 0 > new_gap and close >= previous:
            return [Candidate(i, 1, p["stop"], p["target"])]
    return []
