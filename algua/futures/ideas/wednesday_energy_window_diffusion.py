"""A weekly energy-information clock proxy, not a verified release-date strategy."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "wednesday_energy_window_diffusion",
    "family": "event",
    "mechanism": "Oil-inventory information can reach index futures through energy "
    "equity and inflation hedges with a delay. Follow a participation-backed move in the "
    "usual Wednesday petroleum-report window, hypothesizing that slower cross-asset "
    "hedgers pay the initial index repricing. This is a weekly clock proxy, not proof "
    "that an EIA release occurred or that oil caused the move.",
    "source": "original; EIA Weekly Petroleum Status Report standard Wednesday 10:30 ET "
    "schedule (https://www.eia.gov/petroleum/supply/weekly/); holiday exceptions are NOT "
    "encoded, so this intentionally tests the recurring slot, not an exact event calendar",
    "params": {"move": 12, "volume_pct": 125, "stop": 28, "target": 48},
}


def rule(bars, ctx, p):
    # Cash-session starts have the same calendar date in UTC and Chicago.
    if not bars or bars[0].start.weekday() != 2:
        return []
    # Indices 60..64 are 09:30..09:34 CT, or 10:30..10:34 New York time.
    for i in range(62, min(65, len(bars))):
        move = _t(bars[i].close) - _t(bars[59].close)
        typical = median(b.volume for b in bars[30:60])
        volume = sum(b.volume for b in bars[60 : i + 1])
        if abs(move) < p["move"] or typical <= 0:
            continue
        if 100 * volume >= p["volume_pct"] * typical * (i - 59):
            return [Candidate(i, 1 if move > 0 else -1, p["stop"], p["target"])]
    return []
