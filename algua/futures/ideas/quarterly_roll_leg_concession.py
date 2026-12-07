"""Calendar-spread execution can leave temporary directional hedge-leg impact."""

from datetime import date
from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "quarterly_roll_leg_concession",
    "family": "event",
    "mechanism": "Index-futures roll programs transfer exposure between maturities. "
    "Non-simultaneous legs may temporarily move the active contract during cash-open liquidity; "
    "providing the opposite exposure after the opening half-hour tests compensation for leg risk.",
    "source": "original; CME equity-index quarterly third-Friday expiry convention "
    "(CME Equity Index Roll Dates). Uses the eight weekdays before expiry, not expiry pinning "
    "or post-expiry hedge release. Exact roll flow and the deferred spread are unavailable.",
    "params": {"impulse": 12, "stop": 40, "target": 72},
}


def rule(bars, ctx, p):
    if len(bars) < 30:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    if day.month not in (3, 6, 9, 12) or day.weekday() > 4:
        return []
    first = date(day.year, day.month, 1)
    expiry = date(day.year, day.month, 15 + (4 - first.weekday()) % 7)
    # Tuesday of the preceding week through Thursday of expiry week.
    if not 1 <= (expiry - day).days <= 10:
        return []
    move = _t(bars[29].close) - _t(bars[0].open)
    if abs(move) < p["impulse"]:
        return []
    return [Candidate(29, -1 if move > 0 else 1, p["stop"], p["target"])]
