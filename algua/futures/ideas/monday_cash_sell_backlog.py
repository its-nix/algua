"""Weekend retail sell instructions can outlast the opening auction."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate

META = {
    "id": "monday_cash_sell_backlog",
    "family": "seasonality",
    "mechanism": "Households reviewing portfolios over the weekend may submit net sell "
    "instructions that brokers work after the Monday opening auction. A short position "
    "anticipates that backlog, not Friday's precautionary reduction before weekend risk.",
    "source": "Original intraday hypothesis; Lakonishok and Maberly (1990), The Weekend "
    "Effect: Trading Patterns of Individual and Institutional Investors, motivates the payer, "
    "not a demonstrated MES edge.",
    "params": {"stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    i = 14
    if len(bars) <= i:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    if day.weekday() != 0:
        return []
    return [Candidate(i, -1, p["stop"], p["target"])]
