"""Compare CMES schedule boundaries to the checked-in MES ledger, offline."""

import csv
import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

import exchange_calendars as xcals
import pandas as pd

LEDGER = Path(__file__).resolve().parents[1] / "docs/mes-calendar"


def main() -> None:
    windows = defaultdict(list)
    with (LEDGER / "intervals.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            windows[date.fromisoformat(row["trade_date"])].append(
                (pd.Timestamp(row["opens_utc"]), pd.Timestamp(row["closes_utc"]))
            )

    statuses = {}
    with (LEDGER / "coverage.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            day = date.fromisoformat(row["start_date"])
            while day < date.fromisoformat(row["end_exclusive"]):
                statuses[day] = row["status"]
                day += timedelta(days=1)
    if windows.keys() != {day for day, status in statuses.items() if status == "intervals"}:
        raise ValueError("Interval labels disagree with coverage")

    schedule = xcals.get_calendar("CMES", start=min(statuses), end=max(statuses)).schedule
    labels: defaultdict[str, Counter[str]] = defaultdict(Counter)
    sessions = Counter(exact=0, different=0)
    shared_boundaries: Counter[str] = Counter()
    intervals: Counter[str] = Counter()
    gaps: Counter[str] = Counter()
    for day, status in statuses.items():
        if status in {"partial", "unresolved"}:
            labels[status]["unscored"] += 1
            continue
        stamp = pd.Timestamp(day)
        present = stamp in schedule.index
        labels[status]["cmes_present" if present else "cmes_absent"] += 1
        if status != "intervals":
            continue
        expected = sorted(windows[day])
        actual = []
        if present:
            session = schedule.loc[stamp]
            shared_boundaries["same_open" if expected[0][0] == session.open else "other_open"] += 1
            shared_boundaries[
                "same_close" if expected[-1][1] == session.close else "other_close"
            ] += 1
            if pd.isna(session.break_start):
                actual = [(session.open, session.close)]
            else:
                actual = [(session.open, session.break_start), (session.break_end, session.close)]

        sessions["exact" if expected == actual else "different"] += 1
        intervals["exact"] += len(set(expected) & set(actual))
        intervals["ledger_only"] += len(set(expected) - set(actual))
        intervals["cmes_only"] += len(set(actual) - set(expected))
        if len(expected) > 1:
            expected_gaps = {(a[1], b[0]) for a, b in zip(expected[:-1], expected[1:], strict=True)}
            actual_gaps = {(a[1], b[0]) for a, b in zip(actual[:-1], actual[1:], strict=True)}
            gaps["exact"] += len(expected_gaps & actual_gaps)
            gaps["missing"] += len(expected_gaps - actual_gaps)

    print(
        json.dumps(
            dict(
                exchange_calendars=xcals.__version__,
                labels=labels,
                sessions=sessions,
                shared_label_boundaries=shared_boundaries,
                intervals_on_ledger_labels=intervals,
                ledger_interior_breaks=gaps,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
