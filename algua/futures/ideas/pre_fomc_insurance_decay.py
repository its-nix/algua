"""Cash-session component of insurance demand receding before scheduled FOMC meetings."""

from datetime import date
from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate

META = {
    "id": "pre_fomc_insurance_decay",
    "family": "event",
    "mechanism": "Investors paying for protection ahead of a scheduled policy decision may "
    "leave a positive equity risk premium as insurance demand recedes. Buy on each of the "
    "two calendar days before scheduled decisions, not on announcement reactions.",
    "source": "Lucca and Moench (2015), The Pre-FOMC Announcement Drift; original two-day "
    "cash-only extension. Federal Reserve FOMC calendars and historical meeting calendars: "
    "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",
    "params": {"entry_minute": 60, "stop": 48, "target": 96},
}

# Scheduled decision dates only; emergency meetings and cancelled March 2020 omitted.
# No decisions, surprises or subsequent returns are encoded in this calendar.
DECISIONS = {
    2019: "0130 0320 0501 0619 0731 0918 1030 1211",
    2020: "0129 0429 0610 0729 0916 1105 1216",
    2021: "0127 0317 0428 0616 0728 0922 1103 1215",
    2022: "0126 0316 0504 0615 0727 0921 1102 1214",
    2023: "0201 0322 0503 0614 0726 0920 1101 1213",
    2024: "0131 0320 0501 0612 0731 0918 1107 1218",
    2025: "0129 0319 0507 0618 0730 0917 1029 1210",
    2026: "0128 0318 0429 0617 0729 0916 1028 1209",
}


def rule(bars, ctx, p):
    i = p["entry_minute"] - 1
    if not 0 <= i < len(bars):
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    for token in DECISIONS.get(day.year, "").split():
        decision = date(day.year, int(token[:2]), int(token[2:]))
        if (decision - day).days in (1, 2):
            return [Candidate(i, 1, p["stop"], p["target"])]
    return []
