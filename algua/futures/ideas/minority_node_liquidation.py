"""A two-node auction's smaller inventory pool yields to its larger pool."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "minority_node_liquidation",
    "family": "flow",
    "mechanism": "In a bimodal auction, holders at the smaller node have less supporting "
    "turnover than the dominant cohort. When price leaves the minority node toward the "
    "majority node, their exits may finance convergence between the two inventory pools.",
    "source": "original; two-node volume imbalance, not single-node role reversal",
    "params": {"bucket": 16, "dominance_pct": 140, "room": 32, "stop": 28},
}


def rule(bars, ctx, p):
    width = p["bucket"]
    if width < 1 or len(bars) <= 120:
        return []
    profile = {}
    for b in bars[:120]:
        key = _t(b.close) // width
        profile[key] = profile.get(key, 0) + b.volume
    if not profile or sum(profile.values()) <= 0:
        return []
    peaks = [k for k in sorted(profile) if profile[k] > profile.get(k - 1, 0)
             and profile[k] >= profile.get(k + 1, 0)]
    if len(peaks) < 2:
        return []
    ranked = sorted(peaks, key=lambda k: (-profile[k], k))
    major = ranked[0]
    others = [k for k in ranked[1:] if abs(k - major) >= 3]
    if not others:
        return []
    minor = others[0]
    if profile[major] * 100 < p["dominance_pct"] * profile[minor]:
        return []
    # Require meaningful minority mass, not an isolated tail print.
    if profile[minor] * 100 < 8 * sum(profile.values()):
        return []
    side = 1 if major > minor else -1
    destination = major * width + width // 2
    visited = False
    for i in range(120, min(300, len(bars))):
        close = _t(bars[i].close)
        key = close // width
        if key == minor:
            visited = True
        elif visited:
            room = side * (destination - close)
            if side * (key - minor) > 0 and room >= p["room"]:
                return [Candidate(i, side, p["stop"], room)]
            visited = False
    return []
