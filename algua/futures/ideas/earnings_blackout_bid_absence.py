"""Test a recurring absence of corporate demand, without pretending to know blackouts."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate

META = {
    "id": "earnings_blackout_bid_absence",
    "family": "seasonality",
    "mechanism": "Discretionary corporate repurchases may pause ahead of quarterly "
    "earnings, leaving ordinary equity sellers to accept lower prices without the "
    "usual issuer bid. Short early-quarter cash sessions in the reporting-season "
    "run-up. Scheduled repurchase plans can continue, so the proxy can be wrong.",
    "source": "original; January/April/July/October days 1-14 are a fixed season proxy, "
    "not issuer-specific earnings dates or a claim that SEC rules mandate this window",
    "params": {"stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    i = 59
    if len(bars) <= i:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    if day.weekday() >= 5 or day.month not in (1, 4, 7, 10) or day.day > 14:
        return []
    return [Candidate(i, -1, p["stop"], p["target"])]
