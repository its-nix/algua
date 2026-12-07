"""Follow acceptance outside a demonstrably two-sided mid-session auction."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "two_sided_auction_escape",
    "family": "flow",
    "mechanism": "Repeated traversals encourage liquidity providers to recycle inventory "
    "inside a local auction. Sustained acceptance outside it can force their adverse "
    "inventory to unwind, paying continuation after balance fails.",
    "source": "original; local auction inventory hypothesis, not first opening-range breakout",
    "params": {"balance_minutes": 45, "accept_minutes": 5, "stop": 28, "target": 56},
}


def rule(bars, ctx, p):
    span, wait = p["balance_minutes"], p["accept_minutes"]
    for start in range(60, 241, 30):
        end = start + span
        if end + wait > len(bars):
            break
        auction = bars[start:end]
        high = max(_t(b.high) for b in auction)
        low = min(_t(b.low) for b in auction)
        width = high - low
        if width < p["stop"] or width > 3 * p["stop"]:
            continue
        # Count full outer-quartile alternations, not noisy midpoint crosses.
        zone, traversals = 0, 0
        for b in auction:
            close = _t(b.close)
            new = 1 if close >= high - width / 4 else -1 if close <= low + width / 4 else 0
            if new:
                traversals += int(zone != 0 and new != zone)
                zone = new
        if traversals < 3:
            continue
        for i in range(end + wait - 1, min(end + 30, len(bars), 330)):
            closes = [_t(b.close) for b in bars[i - wait + 1 : i + 1]]
            if min(closes) > high:
                return [Candidate(i, 1, p["stop"], p["target"])]
            if max(closes) < low:
                return [Candidate(i, -1, p["stop"], p["target"])]
    return []
