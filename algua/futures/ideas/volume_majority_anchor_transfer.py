"""Trade a change in the dominant inventory anchor, not a price crossing."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "volume_majority_anchor_transfer",
    "family": "flow",
    "mechanism": "Once post-opening turnover at a separate price node overtakes the old "
    "modal cohort, benchmark-sensitive participants may chase the newly dominant anchor. "
    "Enter on the volume-rank transfer while still at that node, not on a breakout, "
    "old-node cross or minority-cohort stopout. Volume rank is not proof of net inventory.",
    "source": "original; cumulative close-volume anchor replacement hypothesis",
    "params": {"bucket": 16, "separation": 32, "stop": 28, "target": 56},
}


def rule(bars, ctx, p):
    width = p["bucket"]
    if width < 1 or len(bars) <= 90:
        return []
    profile = {}
    for b in bars[:90]:
        key = _t(b.close) // width
        profile[key] = profile.get(key, 0) + b.volume
    if sum(profile.values()) <= 0:
        return []
    old = max(sorted(profile), key=lambda k: profile[k])
    fresh = {}
    for i in range(90, min(len(bars), 300)):
        key = _t(bars[i].close) // width
        before = profile.get(key, 0)
        profile[key] = before + bars[i].volume
        fresh[key] = fresh.get(key, 0) + bars[i].volume
        if abs(key - old) * width < p["separation"]:
            continue
        if (before <= profile[old] < profile[key]
                and fresh[key] * 2 >= profile[key]
                and profile[key] == max(profile.values())):
            return [Candidate(i, 1 if key > old else -1, p["stop"], p["target"])]
    return []
