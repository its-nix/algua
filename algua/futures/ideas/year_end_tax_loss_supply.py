"""Tax-motivated cash-equity supply before the final holiday allocation window."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate

META = {
    "id": "year_end_tax_loss_supply",
    "family": "seasonality",
    "mechanism": "Taxable investors realizing cash-equity losses before year-end may "
    "temporarily prioritize a tax deduction over execution price. Arbitrage can "
    "transmit that supply to futures during cash hours. Short early December, not "
    "the holiday week; broad-index transmission is the weak link, since sold losers "
    "can be replaced with index exposure and tax-loss selling is stock-specific.",
    "source": "original calendar proxy; IRS Publication 550 describes capital gains "
    "and losses and wash sales, https://www.irs.gov/publications/p550; December 1-20 "
    "is a hypothesis window, not an official tax-sale schedule",
    "params": {"stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    i = 59
    if len(bars) <= i:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    if day.weekday() >= 5 or day.month != 12 or day.day > 20:
        return []
    return [Candidate(i, -1, p["stop"], p["target"])]
