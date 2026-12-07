"""A sustained outside auction fails; trade across value rather than to its mode."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "value_reentry_traverse",
    "family": "reversion",
    "mechanism": "Traders accumulating outside morning value become trapped when price "
    "reaccepts inside it. Their liquidation may traverse the accepted area toward its "
    "opposite edge, rather than merely reverting an arbitrary stretch to a modal price.",
    "source": "original; failed-auction hypothesis with approximate close-volume value area",
    "params": {"build": 90, "outside": 10, "room": 32, "stop": 28},
}


def rule(bars, ctx, p):
    n = p["build"]
    if n < 1 or len(bars) <= n:
        return []
    profile = {}
    for b in bars[:n]:
        price = _t(b.close)
        profile[price] = profile.get(price, 0) + b.volume
    total = sum(profile.values())
    if total <= 0:
        return []
    cumulative, edges = 0, []
    for price in sorted(profile):
        cumulative += profile[price]
        while len(edges) < 2 and cumulative * 100 >= (15, 85)[len(edges)] * total:
            edges.append(price)
    low, high = edges
    side, count, armed, inside = 0, 0, 0, 0
    for i in range(n, min(300, len(bars))):
        close = _t(bars[i].close)
        zone = 1 if close > high else -1 if close < low else 0
        if zone:
            count = count + 1 if side == zone else 1
            side, inside = zone, 0
            armed = zone if count >= p["outside"] else 0
        else:
            inside += 1
            if armed and inside >= 3:
                room = close - low if armed > 0 else high - close
                if room >= p["room"]:
                    return [Candidate(i, -armed, p["stop"], room)]
            count = 0
    return []
