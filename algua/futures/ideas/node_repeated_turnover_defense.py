"""Repeated high-turnover tests without a node crossing proxy replenishment."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "node_repeated_turnover_defense",
    "family": "reversion",
    "mechanism": "An aggressive cohort repeatedly tests a heavy morning node but cannot "
    "cross it despite increasing test volume. Replenishing passive inventory may force "
    "that cohort to retreat. Unlike node flip, no crossing or role reversal is required.",
    "source": "original; volume near a frozen node proxies, but cannot identify, absorption",
    "params": {"bucket": 16, "stop": 28, "target": 56},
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
    node = max(sorted(profile), key=lambda k: profile[k])
    center = node * width + width // 2
    side, testing, previous_mass, mass = 0, False, 0, 0
    for i in range(90, min(len(bars), 300)):
        close = _t(bars[i].close)
        if not side:
            if abs(close - center) > width:
                side = 1 if close > center else -1
            continue
        distance = side * (close - center)
        if distance < -width // 2:
            side, testing, previous_mass, mass = 0, False, 0, 0
        elif distance <= width:
            testing = True
            mass += bars[i].volume
        elif testing:
            if previous_mass > 0 and mass > previous_mass:
                return [Candidate(i, side, p["stop"], p["target"])]
            previous_mass, mass, testing = mass, 0, False
    return []
