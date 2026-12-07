"""Late liquidation of inventory around the cash-opening benchmark."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "opening_benchmark_flattening",
    "family": "reversion",
    "mechanism": "On days that repeatedly trade both sides of the cash opening price, "
    "opening-benchmark intermediaries may flatten residual inventory before the close. "
    "Late one-sided urgency could pay a return toward that benchmark rather than VWAP.",
    "source": "original; speculative opening-benchmark inventory unwind, not prior-close recross",
    "params": {"crossings": 4, "distance": 32, "stop": 32},
}


def rule(bars, ctx, p):
    if len(bars) <= 300:
        return []
    anchor = _t(bars[0].open)
    # Five-minute samples and a four-tick deadband avoid counting tick chatter.
    previous, crossings = 0, 0
    for i in range(4, 300, 5):
        delta = _t(bars[i].close) - anchor
        zone = 1 if delta >= 4 else -1 if delta <= -4 else 0
        if zone:
            crossings += int(previous != 0 and previous != zone)
            previous = zone
    delta = _t(bars[300].close) - anchor
    if crossings < p["crossings"] or abs(delta) < p["distance"]:
        return []
    return [Candidate(300, -1 if delta > 0 else 1, p["stop"], abs(delta))]
