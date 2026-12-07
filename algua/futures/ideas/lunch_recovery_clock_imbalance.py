"""Compare completed and censored recovery times after non-overlapping shocks."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "lunch_recovery_clock_imbalance",
    "family": "flow",
    "mechanism": "A latent institutional buyer may replenish declines quickly while allowing "
    "rallies to persist, with the reverse for a seller. The slower-recovering side identifies "
    "inventory demand that can keep paying through the lunch liquidity lull.",
    "source": "original; unlike paired_impact_asymmetry, measure recovery duration after "
    "equal-threshold shocks, not instantaneous price impact per volume",
    "params": {"shock": 6, "delay": 3, "stop": 36, "target": 72},
}


def rule(bars, ctx, p):
    for i in (179, 209, 239, 269):
        if i >= len(bars):
            break
        up, down = [], []
        # Every origin has a fully observed ten-minute follow-up at decision time.
        # Unrecovered shocks get 11, rather than disappearing from the sample.
        for j in range(i - 89, i - 10, 10):
            origin = _t(bars[j - 1].close)
            shock = _t(bars[j].close) - origin
            if abs(shock) < p["shock"]:
                continue
            side = 1 if shock > 0 else -1
            duration = 11
            for k in range(1, 11):
                if side * (_t(bars[j + k].close) - origin) <= 0:
                    duration = k
                    break
            (up if side > 0 else down).append(duration)
        if min(len(up), len(down)) < 2:
            continue
        difference = median(up) - median(down)
        if abs(difference) >= p["delay"]:
            return [Candidate(i, 1 if difference > 0 else -1, p["stop"], p["target"])]
    return []
