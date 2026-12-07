"""A formerly sparse corridor becomes accepted, invalidating a two-node auction."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "auction_valley_refill",
    "family": "reversion",
    "mechanism": "When fresh volume fills the valley between two established inventory "
    "nodes, traders still pricing a two-pool auction may overpay at the old outer nodes. "
    "Fade a subsequent outer-node visit toward the newly accepted valley; this requires "
    "refill rather than the rejected minority-node liquidation or low-occupancy transit.",
    "source": "original; fixed price buckets of minute-close volume, not true VAP",
    "params": {"bucket": 16, "refill_pct": 60, "stop": 28},
}


def rule(bars, ctx, p):
    width = p["bucket"]
    if width < 1 or len(bars) <= 120:
        return []
    profile = {}
    for b in bars[:120]:
        key = _t(b.close) // width
        profile[key] = profile.get(key, 0) + b.volume
    if sum(profile.values()) <= 0:
        return []
    peaks = [k for k in sorted(profile) if profile[k] > profile.get(k - 1, 0)
             and profile[k] >= profile.get(k + 1, 0)]
    if len(peaks) < 2:
        return []
    major = max(peaks, key=lambda k: profile[k])
    others = [k for k in peaks if abs(k - major) >= 4]
    if not others:
        return []
    second = max(others, key=lambda k: profile[k])
    low, high = sorted((major, second))
    valley = min(range(low + 1, high), key=lambda k: profile.get(k, 0))
    reference = min(profile[low], profile[high])
    if 2 * profile.get(valley, 0) >= reference:
        return []
    fresh, accepted_at = 0, None
    destination = valley * width + width // 2
    for i in range(120, min(len(bars), 300)):
        close = _t(bars[i].close)
        key = close // width
        if key == valley:
            fresh += bars[i].volume
            if accepted_at is None and 100 * fresh >= p["refill_pct"] * reference:
                accepted_at = i
        if accepted_at is not None and i > accepted_at and key in (low, high):
            room = abs(destination - close)
            if room >= width * 2:
                side = 1 if destination > close else -1
                return [Candidate(i, side, p["stop"], room)]
    return []
