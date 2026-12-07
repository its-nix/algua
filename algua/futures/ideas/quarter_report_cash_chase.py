"""Quarter-reporting managers chasing a rising cash market rather than benchmark fades."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "quarter_report_cash_chase",
    "family": "flow",
    "mechanism": "Underinvested managers facing a quarter-end holdings report may chase "
    "a rising cash market to reduce visible cash drag. Their purchases could extend "
    "an early gain across the reporting window. Unlike month-end rebalancing or "
    "redemption rules, this predicts buying only into strength, before quarter reports.",
    "source": "original; days 21 through quarter-end proxy reporting pressure; "
    "neither cash balances nor manager incentives are observed in MES",
    "params": {"stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    i = 59
    if len(bars) <= i:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    if day.weekday() >= 5 or day.month not in (3, 6, 9, 12) or day.day < 21:
        return []
    if _t(bars[i].close) <= _t(bars[0].open):
        return []
    return [Candidate(i, 1, p["stop"], p["target"])]
