"""Preannounced first-business-day manufacturing release, 09:00 Chicago time."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "ism_manufacturing_information_step",
    "family": "event",
    "mechanism": "The ISM manufacturing release forces macro allocators to revise equity "
    "exposure. A release-window price innovation relative to the preceding window may "
    "predict slower portfolio implementation, whose urgency pays early liquidity suppliers.",
    "source": "ISM Manufacturing PMI Report On Business release convention: first business "
    "day monthly at 10:00 ET (ismworld.org, Report Release Date Calendar). Original price-only "
    "innovation proxy, not an observed economic surprise; unlike nine_oclock_repricing, "
    "identifies a specific scheduled report rather than an arbitrary daily clock window",
    "params": {"window": 10, "stop": 48, "target": 96},
}


def rule(bars, ctx, p):
    if not bars:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    release = day.replace(day=1)
    # Only New Year's Day and Labor Day can postpone a US month's first weekday.
    # If January 1 is Saturday, observance is in December; Jan 3 remains first.
    while (release.weekday() >= 5
           or (release.month == 1 and (release.day == 1
                                      or (release.day == 2 and release.weekday() == 0)))
           or (release.month == 9 and release.weekday() == 0 and release.day <= 7)):
        release += timedelta(days=1)
    if day != release:
        return []
    n = p["window"]
    i = 29 + n
    if not 1 <= n < 30 or len(bars) <= i:
        return []
    before = _t(bars[29].close) - _t(bars[29 - n].close)
    after = _t(bars[i].close) - _t(bars[29].close)
    innovation = after - before
    if innovation == 0:
        return []
    return [Candidate(i, 1 if innovation > 0 else -1, p["stop"], p["target"])]
