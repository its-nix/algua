"""Trade information arriving during the separate press-conference phase."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "fomc_conference_increment",
    "family": "event",
    "mechanism": "Policy-sensitive allocators digest the chair's explanations more slowly than "
    "the statement headline. Follow each non-overlapping conference-phase price increment; "
    "delayed macro portfolio adjustments would pay for immediacy.",
    "source": "Original; Federal Reserve scheduled FOMC decisions and 14:30 ET conferences, "
    "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm; 2019-2024 only",
    "params": {"stop": 48, "target": 96},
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
    # 13:30-13:45 and 13:45-14:00 CT: separate information increments.
    # A second proposal is not an instruction to pyramid an existing position.
    for start, end in ((300, 314), (315, 329)):
        if end >= len(bars):
            continue
        move = _t(bars[end].close) - _t(bars[start].open)
        if move:
            out.append(Candidate(end, 1 if move > 0 else -1, p["stop"], p["target"]))
    return out
