"""Scheduled event dates (FOMC, CPI, payrolls, Treasury auctions), from official pages.

Sources and checks: ``docs/research/2026-12-13-faithful-tests-preregistration.md``.
"""

from csv import DictReader
from datetime import date
from pathlib import Path

EVENTS = Path(__file__).with_name("event_dates.csv")


def event_dates(kinds: tuple[str, ...]) -> dict[date, set[str]]:
    """Each date with at least one event of ``kinds``, and which ones."""
    out: dict[date, set[str]] = {}
    with EVENTS.open() as fh:
        for row in DictReader(fh):
            if row["event"] in kinds:
                out.setdefault(date.fromisoformat(row["date"]), set()).add(row["event"])
    return out
