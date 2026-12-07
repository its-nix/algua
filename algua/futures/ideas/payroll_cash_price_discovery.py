"""Scheduled payroll days: cash investors finish processing pre-open information."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "payroll_cash_price_discovery",
    "family": "event",
    "mechanism": "On payroll release days, slower cash investors implementing macro exposure "
    "changes may sustain the first cash-session move. They pay immediacy to futures liquidity "
    "providers; no claim is made to observe the release surprise or premarket return.",
    "source": "Original; BLS Employment Situation archived release calendars, "
    "https://www.bls.gov/schedule/news_release/empsit.htm (2019-2024 coverage only)",
    "params": {"observe": 15, "move_min": 8, "stop": 48, "target": 96},
}

# Day of release by month, not the employment reference month. No first-Friday proxy.
_DAYS = {
    2019: (4, 1, 8, 5, 3, 7, 5, 2, 6, 4, 1, 6),
    2020: (10, 7, 6, 3, 8, 5, 2, 7, 4, 2, 6, 4),
    2021: (8, 5, 5, 2, 7, 4, 2, 6, 3, 8, 5, 3),
    2022: (7, 4, 4, 1, 6, 3, 8, 5, 2, 7, 4, 2),
    2023: (6, 3, 10, 7, 5, 2, 7, 4, 1, 6, 3, 8),
    2024: (5, 2, 8, 5, 3, 7, 5, 2, 6, 4, 1, 6),
}


def rule(bars, ctx, p):
    n = p["observe"]
    if n < 1 or len(bars) < n:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    dates = _DAYS.get(day.year)
    if dates is None or day.day != dates[day.month - 1]:
        return []
    move = _t(bars[n - 1].close) - _t(bars[0].open)
    if abs(move) < p["move_min"] or move == 0:
        return []
    return [Candidate(n - 1, 1 if move > 0 else -1, p["stop"], p["target"])]
