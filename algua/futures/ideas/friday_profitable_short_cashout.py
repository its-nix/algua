"""Weekend gap-risk aversion of profitable intraday shorts."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "friday_profitable_short_cashout",
    "family": "seasonality",
    "mechanism": "Short-term sellers with a Friday cash-session profit may buy to realize "
    "it before unhedgeable weekend news. Buy an unrecovered Friday decline before final "
    "liquidations; unlike unconditional Friday inventory sales this predicts buy demand "
    "from profitable shorts, without requiring the open to be reclaimed.",
    "source": "Original weekly profit-realization hypothesis; weekday is known at entry. "
    "OHLC does not identify short positions or their actual acquisition prices.",
    "params": {"decline_min": 16, "stop": 40, "target": 64},
}


def rule(bars, ctx, p):
    i = 299
    if len(bars) <= i:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    if day.weekday() != 4:
        return []
    decline = _t(bars[0].open) - _t(bars[i].close)
    if decline < p["decline_min"]:
        return []
    return [Candidate(i, 1, p["stop"], p["target"])]
