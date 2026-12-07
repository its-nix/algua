"""Buy a measured improvement in trading capacity, independent of price recovery."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "liquidity_cost_normalization_bid",
    "family": "flow",
    "mechanism": "Long-only buyers delaying execution when price impact is expensive may "
    "release orders as trading capacity improves. Buy a sustained fall in minute range per "
    "contract at nondecreasing volume, without requiring recovery of any price anchor.",
    "source": "original; range-per-volume is an imperfect execution-cost proxy, distinct "
    "from afternoon opening-mark recovery and directional participation-followthrough",
    "params": {"cost_pct": 60, "stop": 40, "target": 80},
}


def rule(bars, ctx, p):
    # Exclude the opening burst; compare adjacent equal-length post-opening blocks.
    for i in (119, 179, 239):
        if len(bars) <= i:
            break
        old = bars[i - 89:i - 59]
        middle = bars[i - 59:i - 29]
        recent = bars[i - 29:i + 1]
        blocks = (old, middle, recent)
        volumes = [sum(b.volume for b in block) for block in blocks]
        ranges = [sum(_t(b.high) - _t(b.low) for b in block) for block in blocks]
        if min(volumes) <= 0 or ranges[0] <= 0:
            continue
        if min(volumes[1:]) < volumes[0]:
            continue
        if all(ranges[k] * volumes[0] * 100 <=
               p["cost_pct"] * ranges[0] * volumes[k] for k in (1, 2)):
            return [Candidate(i, 1, p["stop"], p["target"])]
    return []
