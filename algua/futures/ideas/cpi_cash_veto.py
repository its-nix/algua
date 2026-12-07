"""Cash investors veto the overnight inflation interpretation."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "cpi_cash_veto",
    "family": "event",
    "mechanism": "When cash trading opposes the CPI-day overnight gap, macro futures traders "
    "may have to unwind their initial interpretation as cash portfolios express the opposite "
    "valuation. Follow the cash veto, not an unconditional post-release risk bid or gap fade.",
    "source": "Original; BLS CPI release calendar, "
    "https://www.bls.gov/schedule/news_release/cpi.htm; 2019-2024 release dates",
    "params": {"stop": 48, "target": 96},
}

_DAYS = {
    2019: (11, 13, 12, 10, 10, 12, 11, 13, 12, 10, 13, 11),
    2020: (14, 13, 11, 10, 12, 10, 14, 12, 11, 13, 12, 10),
    2021: (13, 10, 10, 13, 12, 10, 13, 11, 14, 13, 10, 10),
    2022: (12, 10, 10, 12, 11, 10, 13, 10, 13, 13, 10, 13),
    2023: (12, 14, 14, 12, 10, 13, 12, 10, 13, 12, 14, 12),
    2024: (11, 13, 12, 10, 15, 12, 11, 14, 11, 10, 13, 11),
}


def rule(bars, ctx, p):
    if not bars or ctx.prior_close is None:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    dates = _DAYS.get(day.year)
    if dates is None or day.day != dates[day.month - 1]:
        return []
    opening = _t(bars[0].open)
    gap = opening - ctx.prior_close
    out = []
    # Separate cash allocation windows; the harness prevents overlapping positions.
    for start, end in ((0, 29), (30, 59)):
        if end >= len(bars):
            continue
        move = _t(bars[end].close) - _t(bars[start].open)
        if gap * move < 0:
            out.append(Candidate(end, 1 if move > 0 else -1, p["stop"], p["target"]))
    return out
