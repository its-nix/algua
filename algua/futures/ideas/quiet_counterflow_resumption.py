"""Join persistent demand after a quiet counterflow pullback, not a breakout."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "quiet_counterflow_resumption",
    "family": "flow",
    "mechanism": "A persistent institutional order can outlast a small profit-taking "
    "pullback. Low participation against the preceding efficient move and subsequent "
    "resumption suggest temporary counterflow is exhausted; the continuing parent order "
    "pays the desk, rather than a clock effect or opening-range break.",
    "source": "original; asymmetric participation during a trend pullback",
    "params": {"drive_ticks": 32, "quiet_pct": 65, "stop": 24, "target": 48},
}


def rule(bars, ctx, p):
    for i in range(45, min(330, len(bars))):
        drive = bars[i - 20 : i - 5]
        pullback = bars[i - 5 : i]
        move = _t(drive[-1].close) - _t(drive[0].open)
        travel = sum(abs(_t(b.close) - _t(b.open)) for b in drive)
        if abs(move) < p["drive_ticks"] or 2 * abs(move) < travel:
            continue
        side = 1 if move > 0 else -1
        retreat = side * (_t(drive[-1].close) - _t(pullback[-1].close))
        if not 8 <= retreat <= abs(move) // 2:
            continue
        volume = sum(b.volume for b in drive)
        if volume <= 0 or 300 * sum(b.volume for b in pullback) > p["quiet_pct"] * volume:
            continue
        # Resume through the last counterflow bar, but remain below the old drive end.
        close = _t(bars[i].close)
        trigger = _t(pullback[-1].high) if side > 0 else _t(pullback[-1].low)
        if side * (close - trigger) > 0 and side * (close - _t(drive[-1].close)) < 0:
            return [Candidate(i, side, p["stop"], p["target"])]
    return []
