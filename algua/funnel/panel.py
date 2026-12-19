"""The funnel's futures markets on one minute grid: what every rule, test and exam reads.

A session runs from 17:00 Chicago the evening before to 15:00 and is labelled by the day it ends,
so a position that closes by the last minute is flat every day. Each market is one integer array of
sessions x ``MINUTES`` x (open, high, low, close, volume), prices in that market's ticks, written
as ``.npy`` files that load memory-mapped.

- A minute with no trade has volume 0 and carries the same contract's last price; before that
  contract's first known price it is 0. Nothing is carried across a roll.
- The contract of a session is the one with the most traded minutes (``v.0`` files fix it from the
  day before); MES files overlap, so MES follows the CME roll calendar.
- A session in which the S&P does not trade from 14:45 to 15:00 is dropped for every market: those
  are early closes and holidays, published in advance.
- A market that does not trade from 14:00 to 15:00 is absent that day (contract 0).

Research panels stop at the sealed start, because ``markets.minutes`` refuses to read further for
anyone but the judge, and ``load`` applies its own ``end`` again.
"""

import json
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from algua.markets.minutes import check_seal, read
from algua.markets.rolls import front_expiry, label
from algua.markets.specs import CT, MES_START, SEALED, TRADED, TRAIN_START

MINUTES = 22 * 60  # 17:00 to 15:00
FIELDS = ("open", "high", "low", "close", "volume")
OFF_GRID = 1e-3  # ticks


def index(hour: int, minute: int = 0) -> int:
    """The grid column of a Chicago clock minute (17:00 is 0, 08:30 is 930)."""
    return ((hour - 17) * 60 + minute) % (24 * 60)


def _gridded(frame: pd.DataFrame, key: str) -> pd.DataFrame:
    """Bars inside the session hours, with ``session`` (end date), ``slot`` and prices in ticks."""
    ct = frame["ts"].dt.tz_convert(CT)
    slot = (ct.dt.hour * 60 + ct.dt.minute - 17 * 60) % (24 * 60)
    session = (ct.dt.tz_localize(None) + pd.Timedelta(hours=7)).dt.normalize()
    out = frame.assign(session=session.dt.date, slot=slot)
    out = out[(slot < MINUTES) & (out["volume"] > 0)].copy()
    tick = TRADED[key].tick
    for name in FIELDS[:4]:
        ticks = out[name].to_numpy() / tick
        whole = np.rint(ticks)
        if len(ticks) and float(np.abs(ticks - whole).max()) > OFF_GRID:
            raise ValueError(f"{key}: a {name} is off the {tick} tick grid")
        out[name] = whole.astype(np.int64)
    return out


def _busiest(bars: pd.DataFrame) -> pd.DataFrame:
    """Only each session's contract with the most traded minutes (ties: lowest id)."""
    count = bars.groupby(["session", "instrument_id"]).size()
    front = {day: inst for day, inst in count.groupby(level="session").idxmax()}
    return bars[bars["instrument_id"] == bars["session"].map(front)]


def _market(raw: Path, key: str, first: date, through: date, cache: Path | None, judge: bool
            ) -> tuple[pd.DataFrame, dict[str, str]]:
    if key != "SP":
        minutes = read(raw, TRADED[key].full, through, cache, judge)
        return _busiest(_gridded(minutes.frame, key)), {key: minutes.fingerprint}
    parts, prints = [], {}
    if through > MES_START:
        minutes = read(raw, "MES", through, cache, judge)
        expiry = label(minutes.frame)
        bars = _gridded(minutes.frame, key)
        fronts = {d: front_expiry(d) for d in bars["session"].unique()}
        on = bars["instrument_id"].map(expiry) == bars["session"].map(fronts)
        parts.append(bars[on & (bars["session"] >= MES_START)])
        prints["MES"] = minutes.fingerprint
    if first < MES_START:
        minutes = read(raw, "ES", min(through, MES_START), cache)
        bars = _busiest(_gridded(minutes.frame, key))
        parts.insert(0, bars[bars["session"] < MES_START])
        prints["ES"] = minutes.fingerprint
    return pd.concat(parts, ignore_index=True), prints


def _fill(days: list[date], bars: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """(sessions x MINUTES x 5 ticks and volume, contract per session) for one market."""
    grid = np.zeros((len(days), MINUTES, len(FIELDS)), dtype=np.int32)
    contract = np.zeros(len(days), dtype=np.int64)
    where = {d: i for i, d in enumerate(days)}
    bars = bars[bars["session"].isin(where)]
    late = bars[bars["slot"] >= index(14)]
    present = set(late["session"].unique())
    bars = bars[bars["session"].isin(present)]
    row = bars["session"].map(where).to_numpy(dtype=int)
    grid[row, bars["slot"].to_numpy(dtype=int)] = bars[list(FIELDS)].to_numpy()
    contract[row] = bars["instrument_id"].to_numpy()
    last: dict[int, int] = {}
    for i in range(len(days)):
        if not contract[i]:
            continue
        close, traded = grid[i, :, 3], grid[i, :, 4] > 0
        at = np.maximum.accumulate(np.where(traded, np.arange(MINUTES), -1))
        carried = np.where(at >= 0, close[at], last.get(int(contract[i]), 0))
        for f in range(4):
            grid[i, ~traded, f] = carried[~traded]
        last[int(contract[i])] = int(close[-1])
    return grid, contract


def build(raw: Path, out: Path, through: date = SEALED, first: date = TRAIN_START,
          cache: Path | None = None, judge: bool = False) -> dict[str, Any]:
    """Write the panel of sessions in ``[first, through)`` and return its description."""
    check_seal(through, judge)  # before the old panel's description goes
    out.mkdir(parents=True, exist_ok=True)
    (out / "panel.json").unlink(missing_ok=True)  # never a description of half-written arrays
    days: list[date] = []
    prints: dict[str, str] = {}
    present: dict[str, int] = {}
    dropped = 0
    for key in TRADED:  # SP first: it decides the sessions
        bars, marks = _market(raw, key, first, through, cache, judge)
        prints |= marks
        if key == "SP":
            inside = bars[(bars["session"] >= first) & (bars["session"] < through)]
            full = set(inside.loc[inside["slot"] >= index(14, 45), "session"].unique())
            weekdays = {d for d in inside["session"].unique() if d.weekday() < 5}
            days = sorted(full)
            dropped = len(weekdays - full)
        grid, contract = _fill(days, bars)
        np.save(out / f"{key}.bars.npy", grid)
        np.save(out / f"{key}.contract.npy", contract)
        present[key] = int((contract > 0).sum())
        del bars, grid
    about = {"first": first.isoformat(), "through": through.isoformat(), "sessions": len(days),
             "dropped": dropped, "present": present, "sources": prints,
             "days": [d.isoformat() for d in days]}
    (out / "panel.json").write_text(json.dumps(about))
    return {k: v for k, v in about.items() if k != "days"}


@dataclass(frozen=True, eq=False)
class Panel:
    days: tuple[date, ...]
    bars: dict[str, np.ndarray]  # sessions x MINUTES x FIELDS, read only
    contract: dict[str, np.ndarray]  # 0 = the market is absent that day
    sources: dict[str, str]
    through: date  # the panel was built from every session before this date

    @classmethod
    def load(cls, path: Path, end: date = SEALED) -> "Panel":
        about = json.loads((path / "panel.json").read_text())
        days = [date.fromisoformat(d) for d in about["days"]]
        n = sum(d < end for d in days)
        bars = {k: np.load(path / f"{k}.bars.npy", mmap_mode="r")[:n] for k in TRADED}
        contract = {k: np.load(path / f"{k}.contract.npy")[:n] for k in TRADED}
        return cls(tuple(days[:n]), bars, contract, about["sources"],
                   min(end, date.fromisoformat(about["through"])))


def synthetic(n: int = 80, start: date = date(2015, 1, 5), seed: int = 7) -> Panel:
    """An invented random-walk panel, for tests and for checking a rule without licensed data."""
    rng = np.random.default_rng(seed)
    days: list[date] = []
    day = start
    while len(days) < n:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    bars, contract = {}, {}
    for key in TRADED:
        steps = rng.integers(-2, 3, (n, MINUTES))
        close = 20_000 + steps.cumsum().reshape(n, MINUTES)
        opening = np.concatenate([[20_000], close.ravel()[:-1]]).reshape(n, MINUTES)
        high = np.maximum(opening, close) + rng.integers(0, 3, (n, MINUTES))
        low = np.minimum(opening, close) - rng.integers(0, 3, (n, MINUTES))
        volume = rng.integers(1, 500, (n, MINUTES))
        grid = np.stack([opening, high, low, close, volume], axis=2).astype(np.int32)
        grid.setflags(write=False)
        bars[key], contract[key] = grid, np.full(n, 1, dtype=np.int64)
    return Panel(tuple(days), bars, contract, {}, day)
