"""Quarterly equity-index contracts on the CME roll calendar, and the stitched S&P history.

A quarterly contract expires on the third Friday of March, June, September and December. It is
rolled eight days earlier (the Thursday of the week before) until the March 2022 contract, and on
the Monday of expiry week from June 2022, when CME moved the roll (the MES reference rolls in
``docs/contracts/mes-rolls-*.csv``). The front contract on a day is the first one whose roll date
is after it.

The S&P history is the full-size ES (``ES.v.0``) before MES first traded on 2019-05-06, then the
MES contract files. ES trades the same index at the same tick, so research may use its minutes in
place of MES; they are never execution prices. ``sp500`` switches on the Chicago calendar day, as
the minute-session tests did; ``daily.market`` switches on the session label (the Sunday-evening
start of the 2019-05-06 session is MES there), as the lab panel did. Each matches the test it
reproduces; one switch rule is the target once those tests have moved.
"""

from datetime import date, timedelta
from pathlib import Path
from statistics import median

import pandas as pd

from algua.markets import views
from algua.markets.minutes import Minutes, read
from algua.markets.specs import CT, MES_START, SEALED

MONDAY_ROLL = date(2022, 6, 17)  # the first expiry rolled on the Monday of expiry week


def roll_date(expiry: date) -> date:
    return expiry - timedelta(days=4 if expiry >= MONDAY_ROLL else 8)


def third_friday(year: int, month: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(4 - first.weekday()) % 7 + 14)


def expiries(first: date, last: date) -> list[date]:
    """Quarterly expiries from the one live on ``first`` through the one live on ``last``."""
    out = [third_friday(y, m) for y in range(first.year, last.year + 2) for m in (3, 6, 9, 12)]
    return [e for e in out if roll_date(e) > first and e - timedelta(days=100) <= last]


def front_expiry(day: date) -> date:
    """The expiry of the contract that is front on ``day`` under the roll calendar."""
    quarters = (third_friday(y, m) for y in (day.year, day.year + 1) for m in (3, 6, 9, 12))
    return next(e for e in quarters if day < roll_date(e))


def label(frame: pd.DataFrame) -> dict[int, date]:
    """Expiry of each contract, from the median UTC date it traded (one contract per expiry).

    This holds for exports that carry each contract only around its front period (``v.0`` runs
    and the MES per-contract files). A contract cut short by an early cutoff can land on the
    previous expiry; that raises "two contracts map to one expiry" rather than mislabel quietly.
    """
    if frame.empty:
        return {}
    days = frame["ts"].dt.date
    live = expiries(days.min(), days.max())
    out: dict[int, date] = {}
    for iid, dates in days.groupby(frame["instrument_id"]):
        middle = median(d.toordinal() for d in dates.unique())
        expiry = next((e for e in live if middle < roll_date(e).toordinal()), None)
        if expiry is None:
            raise ValueError(f"contract {iid} trades outside every live quarterly expiry")
        out[int(iid)] = expiry
    if len(set(out.values())) != len(out):
        raise ValueError("two contracts map to one expiry")
    return out


def sp500(raw: Path, through: date = SEALED, cache: Path | None = None
          ) -> tuple[pd.DataFrame, dict[str, str]]:
    """S&P minute bars localized to Chicago with each row's contract ``expiry``.

    ES rows cover local days before ``MES_START`` and MES rows the days from it. Returns the bars
    and the fingerprints of the sources read.
    """
    parts, prints = [], {}
    for data, keep in (("ES", lambda d: d < MES_START), ("MES", lambda d: d >= MES_START)):
        if data == "MES" and through <= MES_START:  # no MES session exists yet
            continue
        minutes: Minutes = read(raw, data, through, cache)
        prints[data] = minutes.fingerprint
        bars = views.localize(minutes, CT)
        bars = bars[bars["day"].map(keep)]
        expiry = label(bars)
        parts.append(bars.assign(expiry=bars["instrument_id"].map(expiry)))
    return pd.concat(parts, ignore_index=True), prints


def calendar_front(bars: pd.DataFrame) -> pd.DataFrame:
    """Only the rows of each day's roll-calendar front contract."""
    fronts = {d: front_expiry(d) for d in bars["day"].unique()}
    return bars[bars["expiry"] == bars["day"].map(fronts)]
