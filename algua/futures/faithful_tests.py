"""Faithful tests of two documented effects (preregistered 2026-12-13; train/validation only).

Test 1, release-day premium (Savor and Wilson 2013): long one MES from the prior close to the
close of every trading day with a scheduled FOMC statement, CPI or Employment Situation release,
on the daily-bar simulator of ``overnight_ideas`` (ES proxy minutes before MES traded). Test 2,
Treasury auction cycle (Lou, Yan and Zhang 2013): short one ZN from the close five ZN days before
each 10-year auction, long from the auction-day close to the close five days after.

Each day's P&L is divided by one contract's notional at the prior close; t is over every session
in the window with zero on flat days. Protocol and decision rule:
``docs/research/2026-12-13-faithful-tests-preregistration.md``. Sealed dates are never read: both
loaders cut at the sealed start.
"""

from bisect import bisect_left
from csv import DictReader
from datetime import UTC, date, datetime, time
from math import sqrt
from pathlib import Path
from typing import Any

import numpy as np

from algua.data.models import Dataset
from algua.data.store import DataStore
from algua.futures import cross_market
from algua.futures import overnight_ideas as on
from algua.futures.continuation import CT
from algua.futures.continuation_real import LONG_SPLIT, in_era, proxy_contract, snapshot_era
from algua.futures.history_crosswalk import _contracts
from algua.futures.price_partitions import PartitionDates

EVENTS = Path(__file__).with_name("event_dates.csv")
RELEASES = ("fomc", "cpi", "nfp")
ZN_POINT, ZN_SIDE = 1000.0, 1.50 + 15.625
LEG = 5  # ZN trading days on each side of an auction
ROLL_TOL = 1 / 256  # a quarter of ZN's 1/64 tick
BAR, NEAR = 2.70, 1.5
HALF = date(2017, 1, 1)


def event_dates(kinds: tuple[str, ...]) -> dict[date, set[str]]:
    out: dict[date, set[str]] = {}
    with EVENTS.open() as fh:
        for row in DictReader(fh):
            if row["event"] in kinds:
                out.setdefault(date.fromisoformat(row["date"]), set()).add(row["event"])
    return out


def _t(x) -> float:
    x = np.asarray(x, float)
    sd = x.std(ddof=1) if len(x) > 1 else 0.0
    return round(float(x.mean() / sd * sqrt(len(x))), 3) if sd > 0 else 0.0


def _bp(x) -> float | None:
    return round(float(np.mean(x)) * 1e4, 2) if len(x) else None


def summary(days: list[date], net, gross, active) -> dict[str, Any]:
    net, gross, active = np.asarray(net), np.asarray(gross), np.asarray(active, bool)
    early = np.asarray([d < HALF for d in days], bool)
    return {
        "sessions": len(days), "active_days": int(active.sum()), "t": _t(net),
        "gross_t": _t(gross), "net_bp_per_active_day": _bp(net[active]),
        "net_return": round(float(net.sum()), 4),
        "t_before_2017": _t(net[early]), "t_from_2017": _t(net[~early]),
    }


def verdict(train_t: float, validation_return: float) -> str:
    if validation_return > 0 and train_t >= BAR:
        return "clears_screen"
    return "near_miss" if validation_return > 0 and train_t >= NEAR else "fail"


def _parts(days: list[date], split: PartitionDates) -> dict[str, tuple[int, int]]:
    val = bisect_left(days, split.validation_start)
    return {"train": (0, val), "validation": (val, len(days))}


# Test 1: release days in MES.


def front_days(prices: dict[str, dict[date, tuple[float, float]]], contracts,
               split: PartitionDates) -> tuple[list[on.Day], frozenset[int]]:
    """``overnight_ideas.front_days`` over the given contracts (MES plus ES proxy), and gaps.

    ES proxy snapshots hold each contract only while it was the volume front, so a roll day often
    has no next-contract close. The day after such a roll is a gap: its return would cross
    contracts, so no position is held over it.
    """
    ordered = sorted(contracts, key=lambda c: c.roll_date)
    front = {}
    for day in sorted({d for p in prices.values() for d in p}):
        c = next((c for c in ordered if day < c.roll_date), None)
        if c and split.train_start <= day < split.sealed_start and day in prices.get(c.symbol, {}):
            front[day] = c.symbol
    keys, out, gaps = sorted(front), [], set()
    for i, (day, nxt) in enumerate(zip(keys, [*keys[1:], None], strict=True)):
        roll = None
        if nxt is not None and front[nxt] != front[day]:
            if day in prices[front[nxt]]:
                roll = prices[front[nxt]][day][1]
            else:
                gaps.add(i + 1)
        out.append(on.Day(day, front[day], *prices[front[day]][day], roll))
    return out, frozenset(gaps)


def load_mes(store: DataStore,
             split: PartitionDates = LONG_SPLIT) -> tuple[list[on.Day], frozenset[int]]:
    cutoff = datetime.combine(split.sealed_start, time(0), CT).astimezone(UTC)
    contracts = {c.symbol: c for c in _contracts()}
    prices: dict[str, dict[date, tuple[float, float]]] = {}
    for record in store.list_snapshots(Dataset.BARS):
        era = snapshot_era(record)
        if era is None:
            continue
        sym = record.symbols[0]
        if era == "es_proxy":
            contracts.setdefault(sym, proxy_contract(record))
        elif sym not in contracts:
            continue
        frame = store.read_bars(record.snapshot_id, end=cutoff)
        if frame.empty:
            continue
        daily = {d: v for d, v in on.daily_prices(frame).items() if in_era(era, d)}
        prices.setdefault(sym, {}).update(daily)
    return front_days(prices, list(contracts.values()), split)


def release_days(days: list[on.Day], events: dict[date, set[str]],
                 split: PartitionDates = LONG_SPLIT,
                 gaps: frozenset[int] = frozenset()) -> dict[str, Any]:
    hit = {i for i, d in enumerate(days) if d.day in events and i not in gaps}

    def signal(_ix, i: int) -> tuple[int, int]:
        return (1, 1) if i in hit else (0, 0)

    ix = on._index(days)
    dates = [d.day for d in days]
    out: dict[str, Any] = {}
    for part, (a, b) in _parts(dates, split).items():
        run = on.simulate(days, ix, signal, a, b)
        notional = [on.POINT_USD * (days[i - 1].carry if i > a else days[a].close)
                    for i in range(a, b)]
        net = np.asarray(run["pnl"]) / np.asarray(notional)
        move = np.asarray([0.0] + [days[i].close / days[i - 1].carry - 1 for i in range(a + 1, b)])
        active = np.asarray([i in hit and i > a for i in range(a, b)], bool)
        gap = np.asarray([i in gaps or i == a for i in range(a, b)], bool)
        row = summary(dates[a:b], net, np.where(active, move, 0.0), active)
        row["trades"] = len(run["trades"])
        dropped = [i for i in range(a, b) if i in gaps and dates[i] in events]
        row["events_dropped_at_roll_gaps"] = len(dropped)
        for kind in RELEASES:
            on_kind = np.asarray([kind in events.get(dates[i], ()) for i in range(a, b)], bool)
            row[f"gross_bp_{kind}"] = _bp(move[on_kind & active])
        hot, rest = move[active], move[~active & ~gap]
        row["gross_bp_other_days"] = _bp(rest)
        row["event_minus_other_t"] = 0.0
        if len(hot) > 1 and len(rest) > 1:
            se = sqrt(hot.var(ddof=1) / len(hot) + rest.var(ddof=1) / len(rest))
            if se > 0:
                row["event_minus_other_t"] = round(float((hot.mean() - rest.mean()) / se), 3)
        out[part] = row
    return out


# Test 2: Treasury auction cycle in ZN.


def load_zn(store: DataStore, split: PartitionDates = LONG_SPLIT):
    """(days, close, previous close of the same contract) of ZN before the sealed start."""
    paths = cross_market.load(store.data_dir, split.sealed_start)
    rows = []
    for day in sorted(paths):
        zn = paths[day].get("ZN")
        if day < split.train_start or zn is None or zn.prev_cash_close is None:
            continue
        close = zn.closes[-1]
        if np.isfinite(close):
            rows.append((day, float(close), float(zn.prev_cash_close)))
    return [r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows]


def auction_positions(days: list[date], auctions: list[date]) -> tuple[np.ndarray, list[date]]:
    """Position held over each day's return: -1 for the five days up to the auction, +1 after."""
    pos = np.zeros(len(days), int)
    index = {d: i for i, d in enumerate(days)}
    missing = []
    for a in auctions:
        k = index.get(a)
        if k is None:
            if days and days[0] <= a <= days[-1]:
                missing.append(a)
            continue
        pos[max(k - LEG + 1, 0):k + 1] = -1
        pos[k + 1:k + 1 + LEG] = 1
    return pos, missing


def auction_cycle(days: list[date], close: list[float], prev: list[float], auctions: list[date],
                  split: PartitionDates = LONG_SPLIT) -> dict[str, Any]:
    c, p = np.asarray(close), np.asarray(prev)
    pos, missing = auction_positions(days, auctions)
    move = c / p - 1  # within one contract
    # The front contract changed today when its previous close is not yesterday's front close
    # (closes are cached as float32, so a quarter tick is the tolerance).
    rolled = np.r_[False, np.abs(p[1:] - c[:-1]) > ROLL_TOL]
    # Sides traded at each day's close (into tomorrow's position), plus two on a roll while held.
    nxt = np.r_[pos[1:], 0]
    sides = np.abs(nxt - pos) + np.where(rolled & (pos != 0), 2, 0)
    gross = pos * move
    net = gross - sides * ZN_SIDE / (ZN_POINT * c)
    out: dict[str, Any] = {"auctions_missing": [str(d) for d in missing]}
    for part, (a, b) in _parts(days, split).items():
        g, n, act = gross[a:b], net[a:b], pos[a:b] != 0
        row = summary(days[a:b], n, g, act)
        held = pos[a:b]
        row["legs"] = int(np.sum((held != 0) & (held != np.r_[0, held[:-1]])))
        row["gross_bp_short_leg"] = _bp(g[pos[a:b] < 0])
        row["gross_bp_long_leg"] = _bp(g[pos[a:b] > 0])
        out[part] = row
    return out


def run(store: DataStore) -> dict[str, Any]:
    days, gaps = load_mes(store)
    t1 = release_days(days, event_dates(RELEASES), gaps=gaps)
    t1["roll_gaps"] = len(gaps)
    zdays, close, prev = load_zn(store)
    auctions = sorted(event_dates(("auction_10y",)))
    t2 = auction_cycle(zdays, close, prev, auctions)
    for t in (t1, t2):
        t["verdict"] = verdict(t["train"]["t"], t["validation"]["net_return"])
    return {"evidence": "research_backtest", "sealed": "not read",
            "release_days_mes": t1, "auction_cycle_zn": t2}
