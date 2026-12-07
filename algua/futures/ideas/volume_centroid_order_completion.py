"""Volume migrating earlier inside a directional execution block suggests completion."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "volume_centroid_order_completion",
    "family": "flow",
    "mechanism": "A front-loaded parent order can leave price drifting after most inventory "
    "has transferred. Fade a directional half-hour whose volume centroid is early; the "
    "completed buyer or seller no longer supports the marginal price concession.",
    "source": "Original; volume-time centroid as an unverified parent-order completion proxy",
    "params": {"centroid_pct": 40, "move_min": 16, "stop": 40, "target": 64},
}


def rule(bars, ctx, p):
    # Exclude the opening and closing auctions' mechanical volume slopes.
    for end in (119, 149, 179, 209, 239, 269):
        if end >= len(bars):
            break
        window = bars[end - 29 : end + 1]
        volume = sum(b.volume for b in window)
        if volume <= 0:
            continue
        centroid = sum(j * b.volume for j, b in enumerate(window))
        move = _t(window[-1].close) - _t(window[0].open)
        if 100 * centroid <= p["centroid_pct"] * 29 * volume and abs(move) >= p["move_min"]:
            return [Candidate(end, -1 if move > 0 else 1, p["stop"], p["target"])]
    return []
