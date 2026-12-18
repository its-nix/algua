"""What a rule knows of the calendar: today's scheduled releases and the sessions left in the month.

Both are schedules published before the day, never read from the panel, so a rule may see them
from the session's first minute (rule 1).

- Releases come from ``algua/markets/event_dates.csv``: the official date and New York time of every
  scheduled FOMC statement (unscheduled meetings and calls are not in it), CPI and payrolls report
  (BLS release archives) and 7-, 10- and 30-year Treasury auction, reopenings included (Treasury
  FiscalData, and TreasuryDirect for four after 2026-10-22). A report that a shutdown moved (2013,
  2025) is on its new date, which BLS announced days before it. Sources and checks:
  ``docs/research/2026-12-13-faithful-tests-preregistration.md``. The file lists every release from
  ``LISTED[0]`` to before ``LISTED[1]``; a day outside that is refused, never shown as quiet.
- Sessions left: NYSE sessions are weekdays less its regular holidays, which follow fixed rules
  known years ahead. Closings announced only days before (the 2012 storm, days of mourning) still
  count as sessions, since a decision made before the announcement could not know of them.
"""

from csv import DictReader
from datetime import date, timedelta
from functools import cache
from types import MappingProxyType as Fixed

import exchange_calendars as xcals
import pandas as pd

from algua.funnel.panel import index
from algua.markets.events import EVENTS

LISTED = (date(2010, 1, 1), date(2026, 11, 26))  # the second is the sealed data's end
KINDS = ("fomc", "cpi", "nfp", "auction_7y", "auction_10y", "auction_30y")
NONE: Fixed[str, int] = Fixed({})


def releases(day: date) -> Fixed[str, int]:
    """Today's scheduled releases and the grid minute (Chicago) at which each comes out."""
    if not LISTED[0] <= day < LISTED[1]:
        raise ValueError(f"{day}: the release dates are listed from {LISTED[0]} to {LISTED[1]}")
    return _all().get(day, NONE)


@cache
def _all() -> dict[date, Fixed[str, int]]:
    out: dict[date, dict[str, int]] = {}
    with EVENTS.open() as fh:
        for row in DictReader(fh):
            if row["event"] not in KINDS:
                raise ValueError(f"unknown event {row['event']}")
            hour, minute = map(int, row["time_et"].split(":"))
            today = out.setdefault(date.fromisoformat(row["date"]), {})
            if row["event"] in today:
                raise ValueError(f"{row['event']} twice on {row['date']}")
            today[row["event"]] = index(hour - 1, minute)  # Chicago is New York less an hour
    return {d: Fixed(found) for d, found in out.items()}


def sessions_left(day: date) -> int:
    """Scheduled NYSE sessions after ``day`` in its month: 0 on the month's last session."""
    return sum(d > day for d in _month(day.year, day.month))


@cache
def _month(year: int, month: int) -> tuple[date, ...]:
    first = date(year, month, 1)
    last = (first + timedelta(days=31)).replace(day=1) - timedelta(days=1)
    step = pd.offsets.CustomBusinessDay(calendar=xcals.get_calendar("XNYS").regular_holidays)
    return tuple(d.date() for d in pd.date_range(first, last, freq=step))
