"""A later execution cohort can displace an earlier session benchmark."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "sequential_benchmark_inventory_transfer",
    "family": "flow",
    "mechanism": "Morning and afternoon execution cohorts can have different inventory costs. "
    "When substantial later turnover establishes a different benchmark, morning intermediaries "
    "exiting at their old cost may temporarily push price away from the newer benchmark; "
    "supply that liquidation toward the later cohort's cost.",
    "source": "original; competing fixed-window VWAP cohorts. Unlike modal_inventory_return "
    "or high_volume_node_flip this requires chronological benchmark displacement and later "
    "turnover at least half the early turnover, not a histogram node or session VWAP stretch.",
    "params": {"separation": 24, "touch_band": 8, "stop": 32, "target": 56},
}


def rule(bars, ctx, p):
    if len(bars) < 241:
        return []
    early, late = bars[:120], bars[120:240]
    v1, v2 = sum(b.volume for b in early), sum(b.volume for b in late)
    if v1 <= 0 or v2 <= 0 or 2 * v2 < v1:
        return []
    a = sum((_t(b.high) + _t(b.low) + _t(b.close)) * b.volume for b in early) / (3 * v1)
    b = sum((_t(b.high) + _t(b.low) + _t(b.close)) * b.volume for b in late) / (3 * v2)
    if abs(b - a) < p["separation"]:
        return []
    side = 1 if b > a else -1
    # Price must initially be in the newer cohort before visiting the old cost.
    if side * (_t(bars[239].close) - (a + b) / 2) <= 0:
        return []
    for i in range(240, min(330, len(bars))):
        close = _t(bars[i].close)
        if side * (close - a) < -p["touch_band"]:
            return []
        if abs(close - a) <= p["touch_band"]:
            target = min(p["target"], int(side * (b - close)))
            if target > 0:
                return [Candidate(i, side, p["stop"], target)]
    return []
