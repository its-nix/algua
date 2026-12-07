"""Repeated identical extrema proxy a replenished passive price, not its depletion."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "opening_replenished_quote",
    "family": "reversion",
    "mechanism": "A large passive opening supplier can repeatedly refill the same quoted "
    "price. Aggressors unable to clear that price pay when the supplier pushes inventory "
    "away; the desk follows rejection rather than anticipating barrier depletion.",
    "source": "original; exact-tick repeated extrema and separated visits, not the "
    "volume/impact comparison of opening_effort_absorption or a swept-and-reclaimed stop",
    "params": {"visits": 3, "rejection": 8, "stop": 24, "target": 48},
}


def rule(bars, ctx, p):
    for i in range(19, min(60, len(bars))):
        window = bars[i - 19:i + 1]
        high = max(_t(b.high) for b in window)
        low = min(_t(b.low) for b in window)
        close = _t(window[-1].close)
        signals = []
        for side, level in ((-1, high), (1, low)):
            touches = [j for j, b in enumerate(window[:-1])
                       if _t(b.high if side < 0 else b.low) == level]
            visits = []
            for j in touches:
                if not visits or j - visits[-1] >= 3:
                    visits.append(j)
            if len(visits) < p["visits"] or visits[-1] < 15:
                continue
            distance = side * (close - level)
            if p["rejection"] <= distance <= 2 * p["rejection"]:
                signals.append(side)
        if len(signals) == 1:
            return [Candidate(i, signals[0], p["stop"], p["target"])]
    return []
