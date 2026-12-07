"""Long-volatility positions can carry short equity hedges into AM settlement."""

from datetime import date, timedelta
from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate

META = {
    "id": "vix_settlement_equity_hedge_release",
    "family": "event",
    "mechanism": "Dealers long VIX exposure against customer volatility sales may hedge "
    "its negative equity beta with long equities; conversely customer long-volatility "
    "protection leaves dealers short volatility and short equity hedges. The hypothesis "
    "is that the latter dominates and settlement releases short equity hedges, producing "
    "cash-session buying. The inventory sign is explicitly unobserved.",
    "source": "Original directional hedge-release hypothesis; Cboe VIX futures settlement "
    "is 30 days before next month's third-Friday SPX expiry: "
    "https://www.cboe.com/tradable_products/vix/vix_futures/specifications/. "
    "Holiday-exception months are omitted rather than approximated.",
    "params": {"stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    i = 9
    if len(bars) <= i:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    year = day.year + (day.month == 12)
    month = day.month % 12 + 1
    first = date(year, month, 1)
    expiry = first + timedelta(days=(4 - first.weekday()) % 7 + 14)
    # Gregorian Easter: exclude the Good-Friday exception to the standard rule.
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    j, k = divmod(c, 4)
    correction = (32 + 2 * e + 2 * j - h - k) % 7
    m = (a + 11 * h + 22 * correction) // 451
    value = h + correction - 7 * m + 114
    easter = date(year, value // 31, value % 31 + 1)
    if expiry == easter - timedelta(days=2):
        return []
    settlement = expiry - timedelta(days=30)
    # Juneteenth exchange observance began in 2022; also exclude observed Friday 18th.
    if year >= 2022 and expiry.month == 6 and expiry.day in (18, 19):
        return []
    if day.year >= 2022 and settlement.month == 6 and settlement.day == 19:
        return []
    if day != settlement:
        return []
    return [Candidate(i, 1, p["stop"], p["target"])]
