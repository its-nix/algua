"""Test a risk-transfer seller before the weekend, with no price direction filter."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate

META = {
    "id": "friday_weekend_inventory_sale",
    "family": "flow",
    "mechanism": "Leveraged long holders unable to tolerate weekend news may reduce inventory "
    "during Friday afternoon. Anticipating their mandated selling could pay a short futures "
    "position before the overnight risk begins; no weekend position is held.",
    "source": "Original; weekend inventory-transfer hypothesis, not a documented MES edge",
    "params": {"stop": 32, "target": 64},
}


def rule(bars, ctx, p):
    i = 299  # 13:30 CT, with 85 minutes left before the desk's timed exit.
    if len(bars) <= i:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    if day.weekday() != 4:
        return []
    return [Candidate(i, -1, p["stop"], p["target"])]
