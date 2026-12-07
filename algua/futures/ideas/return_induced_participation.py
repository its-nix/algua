"""Trade the direction that recruits subsequent, rather than simultaneous, volume."""

from math import sqrt

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "return_induced_participation",
    "family": "flow",
    "mechanism": "Attention-sensitive execution desks may accelerate after price moves "
    "in their desired direction. When upward (downward) returns systematically recruit "
    "subsequent participation, unfinished buyers (sellers) may pay for further movement. "
    "This is a lagged response hypothesis, not contemporaneous volume-price covariance.",
    "source": "original; minute volume cannot identify traders or signed order flow",
    "params": {"response_pct": 25, "stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    i = 119
    if len(bars) <= i:
        return []
    returns, responses = [], []
    # Every response finishes by the decision bar. A local volume ratio removes
    # volume level, though it cannot completely remove the intraday volume curve.
    for j in range(33, i - 2):
        before = sum(b.volume for b in bars[j - 3:j])
        after = sum(b.volume for b in bars[j + 1:j + 4])
        if before + after <= 0:
            continue
        returns.append(_t(bars[j].close) - _t(bars[j - 1].close))
        responses.append((after - before) / (after + before))
    n = len(returns)
    if n < 60:
        return []
    xmean, ymean = sum(returns) / n, sum(responses) / n
    covariance = sum((x - xmean) * (y - ymean)
                     for x, y in zip(returns, responses, strict=True))
    xenergy = sum((x - xmean) ** 2 for x in returns)
    yenergy = sum((y - ymean) ** 2 for y in responses)
    scale = sqrt(xenergy * yenergy)
    if scale == 0 or covariance == 0 or 100 * abs(covariance) < p["response_pct"] * scale:
        return []
    return [Candidate(i, 1 if covariance > 0 else -1, p["stop"], p["target"])]
