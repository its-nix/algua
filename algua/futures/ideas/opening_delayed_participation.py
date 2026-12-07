"""Late opening participation rather than a single information shock."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "opening_delayed_participation",
    "family": "flow",
    "mechanism": "Cash execution desks that wait for initial price discovery may release "
    "unfinished orders after the opening rush. Rising ten-minute participation after an "
    "initial lull proxies that backlog; trade with its repricing before execution finishes.",
    "source": "original; unlike shock_followthrough_participation this requires a broad "
    "opening volume trough and restart, not an isolated shock or retained impulse",
    "params": {"growth_pct": 125, "move": 16, "stop": 36, "target": 72},
}


def rule(bars, ctx, p):
    if len(bars) < 30:
        return []
    early = sum(b.volume for b in bars[:10])
    lull = sum(b.volume for b in bars[10:20])
    late = sum(b.volume for b in bars[20:30])
    move = _t(bars[29].close) - _t(bars[19].close)
    if lull <= 0 or lull >= early or late * 100 < p["growth_pct"] * lull:
        return []
    if abs(move) < p["move"]:
        return []
    # Reject isolated shocks: the restart should be spread across minutes.
    if max(b.volume for b in bars[20:30]) * 3 > late:
        return []
    return [Candidate(29, 1 if move > 0 else -1, p["stop"], p["target"])]
