"""Supply liquidity to statement-only repricing before the chair speaks."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "fomc_headline_inventory_unwind",
    "family": "event",
    "mechanism": "Headline-sensitive traders buy or sell the statement into temporarily thin "
    "liquidity. Their inventory reduction before the conference can reverse that initial "
    "impact; this supplies liquidity rather than following conference information.",
    "source": "Original; Federal Reserve scheduled 14:00 ET decisions, "
    "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm; 2019-2024 only",
    "params": {"stop": 48, "target": 64},
}

_DATES = {
    2019: "0130 0320 0501 0619 0731 0918 1030 1211",
    2020: "0129 0429 0610 0729 0916 1105 1216",
    2021: "0127 0317 0428 0616 0728 0922 1103 1215",
    2022: "0126 0316 0504 0615 0727 0921 1102 1214",
    2023: "0201 0322 0503 0614 0726 0920 1101 1213",
    2024: "0131 0320 0501 0612 0731 0918 1107 1218",
}


def rule(bars, ctx, p):
    if not bars:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    if day.strftime("%m%d") not in _DATES.get(day.year, "").split():
        return []
    out = []
    for start, end in ((270, 274), (275, 284)):
        if end >= len(bars):
            continue
        move = _t(bars[end].close) - _t(bars[start].open)
        if move:
            out.append(Candidate(end, -1 if move > 0 else 1, p["stop"], p["target"]))
    return out
