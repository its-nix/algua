"""Join European execution completion BEFORE, not after, the cash close."""

from datetime import datetime
from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

_LONDON = ZoneInfo("Europe/London")

META = {
    "id": "european_preclose_completion",
    "family": "seasonality",
    "mechanism": "European allocators with a cash-close deadline may accelerate unfinished "
    "US equity hedges in the last half-hour of their day. Join the preceding half-hour's "
    "direction before that deadline, rather than fading inventory after the close.",
    "source": "original; London Stock Exchange regular cash close 16:30 Europe/London; "
    "https://www.londonstockexchange.com/trade/trading-access/business-days",
    "params": {"move": 16, "stop": 32, "target": 56},
}


def rule(bars, ctx, p):
    if not bars:
        return []
    day = bars[0].end.astimezone(_LONDON).date()
    # Calendar-time conversion incorporates the US/UK DST mismatch without hindsight.
    deadline = datetime(day.year, day.month, day.day, 16, 0, tzinfo=_LONDON)
    for i, bar in enumerate(bars):
        if bar.end < deadline:
            continue
        if i < 30:
            return []
        move = _t(bar.close) - _t(bars[i - 30].close)
        if abs(move) < p["move"]:
            return []
        return [Candidate(i, 1 if move > 0 else -1, p["stop"], p["target"])]
    return []
