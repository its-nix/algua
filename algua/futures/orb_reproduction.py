"""Zarattini and Aziz 5-minute opening-range breakout on MES and NQ (preregistered 2026-12-13).

The first 5-minute candle of the cash session picks the side (green long, red short, flat no
trade). Entry at the 08:35 CT open, stop at the far end of that candle, target 10 times the risk,
otherwise out at the 14:59 CT close. A minute touching both stop and target counts as the stop.
Each day's net P&L is divided by one contract's notional at entry; t is over every session.

Protocol and decision rule: ``docs/research/2026-12-13-orb-reproduction-preregistration.md``.
Train/validation only: MES is cut at the sealed start and NQ files after it are never opened.
"""

from bisect import bisect_left
from datetime import date
from math import sqrt
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np
import pandas as pd

from algua.data.store import DataStore
from algua.futures.continuation import CT
from algua.futures.continuation_real import LONG_SPLIT, load_sessions
from algua.futures.faithful_tests import BAR, NEAR, _parts, _t, summary
from algua.futures.price_partitions import PartitionDates

CASH, FIRST, TARGET_R = 390, 5, 10
COINS, SEED, COIN_MAX = 200, 20261213, 0.05
REPRO = (date(2018, 5, 1), date(2023, 2, 17))  # Algovibes's window that overlaps the paper
PAPER_WIN, ALGOVIBES_SHARPE, WIN_BAND = 0.24, 1.17, 0.06
_OHLC = ["open", "high", "low", "close"]


class Spec(NamedTuple):
    point: float  # USD per index point (micro contract)
    fee: float  # USD commission per side
    tick: float  # index points


SPECS = {"MES": Spec(5.0, 0.60, 0.25), "NQ": Spec(2.0, 0.60, 0.25)}


class Trade(NamedTuple):
    side: int
    entry: float
    exit: float
    risk: float
    stopped: bool


def trade(bars: np.ndarray, side: int | None = None) -> Trade | None:
    """The day's trade from a (minutes, 4) OHLC array; ``side`` overrides the candle (coin runs)."""
    o, h, low, c = bars.T
    if side is None:
        if c[FIRST - 1] == o[0]:
            return None
        side = 1 if c[FIRST - 1] > o[0] else -1
    entry = float(o[FIRST])
    stop = float(low[:FIRST].min() if side > 0 else h[:FIRST].max())
    risk = (entry - stop) * side
    if risk <= 0:
        return None
    target = entry + side * TARGET_R * risk
    hi, lo = h[FIRST:], low[FIRST:]
    hit_stop = lo <= stop if side > 0 else hi >= stop
    hit_target = hi >= target if side > 0 else lo <= target
    n = len(hi)
    s = int(np.argmax(hit_stop)) if hit_stop.any() else n
    t = int(np.argmax(hit_target)) if hit_target.any() else n
    if s < n and s <= t:
        return Trade(side, entry, stop, risk, True)
    if t < n:
        return Trade(side, entry, target, risk, False)
    return Trade(side, entry, float(c[-1]), risk, False)


def cost_points(spec: Spec, stopped: bool) -> float:
    side = spec.fee / spec.point + spec.tick
    return 2 * side + (spec.tick if stopped else 0.0)


def simulate(bars: list[np.ndarray], spec: Spec, sides=None) -> dict[str, np.ndarray]:
    n = len(bars)
    net, gross, r = np.zeros(n), np.zeros(n), np.full(n, np.nan)
    traded = np.zeros(n, bool)
    for i, day in enumerate(bars):
        side = None if sides is None else int(sides[i])
        if side == 0:
            continue
        tr = trade(day, side)
        if tr is None:
            continue
        move = tr.side * (tr.exit - tr.entry)
        points = move - cost_points(spec, tr.stopped)
        net[i], gross[i], r[i] = points / tr.entry, move / tr.entry, points / tr.risk
        traded[i] = True
    return {"net": net, "gross": gross, "r": r, "traded": traded}


def _sharpe(x: np.ndarray) -> float:
    sd = x.std(ddof=1) if len(x) > 1 else 0.0
    return round(float(x.mean() / sd * sqrt(252)), 3) if sd > 0 else 0.0


def verdict(train_t: float, validation_return: float, coin_share: float) -> str:
    if validation_return > 0 and train_t >= BAR and coin_share <= COIN_MAX:
        return "clears_screen"
    return "near_miss" if validation_return > 0 and train_t >= NEAR else "fail"


def report(sessions: dict[date, np.ndarray], spec: Spec, split: PartitionDates = LONG_SPLIT,
           coins: int = COINS) -> dict[str, Any]:
    days = sorted(sessions)
    bars = [sessions[d] for d in days]
    run = simulate(bars, spec)
    parts = _parts(days, split)
    out: dict[str, Any] = {"sessions": len(days)}
    for part, (a, b) in parts.items():
        sl = slice(a, b)
        row = summary(days[a:b], run["net"][sl], run["gross"][sl], run["traded"][sl])
        r = run["r"][sl][run["traded"][sl]]
        row["trades"] = int(run["traded"][sl].sum())
        row["mean_r"] = round(float(r.mean()), 3) if len(r) else None
        row["win_rate"] = round(float((r > 0).mean()), 3) if len(r) else None
        row["sharpe"] = _sharpe(run["net"][sl])
        years = {}
        for y in sorted({d.year for d in days[a:b]}):
            m = np.asarray([d.year == y for d in days[a:b]], bool)
            years[str(y)] = round(float(run["net"][sl][m].sum()), 4)
        row["return_by_year"] = years
        out[part] = row
    lo, hi = bisect_left(days, REPRO[0]), bisect_left(days, REPRO[1])
    r = run["r"][lo:hi][run["traded"][lo:hi]]
    win = float((r > 0).mean()) if len(r) else 0.0
    sharpe = _sharpe(run["net"][lo:hi])
    out["reproduction_2018_05_to_2023_02"] = {
        "sessions": hi - lo, "win_rate": round(win, 3), "sharpe": sharpe,
        "reproduces": abs(win - PAPER_WIN) <= WIN_BAND and sharpe >= ALGOVIBES_SHARPE / 2,
    }
    a, b = parts["train"]
    real_t = out["train"]["t"]
    eligible = np.asarray([trade(x) is not None for x in bars], bool)
    reached = 0
    for k in range(coins):
        sides = np.random.default_rng(SEED + k).choice([-1, 1], len(bars)) * eligible
        reached += _t(simulate(bars[a:b], spec, sides[a:b])["net"]) >= real_t
    out["coin_runs"] = coins
    out["coin_share_reaching_train_t"] = round(reached / coins, 4) if coins else None
    out["verdict"] = verdict(real_t, out["validation"]["net_return"],
                             out["coin_share_reaching_train_t"] or 0.0)
    return out


def load_mes(store: DataStore, split: PartitionDates = LONG_SPLIT) -> dict[date, np.ndarray]:
    sessions, _ = load_sessions(store, split)
    return {d: np.asarray([[float(getattr(b, k)) for k in _OHLC] for b in bars])
            for d, bars in sessions.items()}


def load_nq(raw: Path, split: PartitionDates = LONG_SPLIT) -> dict[date, np.ndarray]:
    """Front-contract (most cash volume) NQ cash sessions; files from the sealed start unread."""
    cutoff = pd.Timestamp(split.sealed_start, tz=CT).tz_convert("UTC")
    frames = []
    for path in sorted((raw / "markets-raw" / "NQ").glob("NQ.v.0_ohlcv-1m_*.csv")):
        if date.fromisoformat(path.stem.split("_")[-2]) >= split.sealed_start:
            continue
        f = pd.read_csv(path, usecols=["ts_event", "instrument_id", *_OHLC, "volume"])
        ts = pd.to_datetime(f.pop("ts_event"), utc=True)
        frames.append(f.assign(ts=ts)[ts < cutoff])
    if not frames:
        return {}
    bars = pd.concat(frames, ignore_index=True)
    ct = bars["ts"].dt.tz_convert(CT)
    bars = bars.assign(day=ct.dt.date, minute=ct.dt.hour * 60 + ct.dt.minute - 510)
    cash = bars[(bars["minute"] >= 0) & (bars["minute"] < CASH)]
    volume = cash.groupby(["day", "instrument_id"])["volume"].sum()
    front = dict(volume.groupby(level="day").idxmax().to_list())
    out = {}
    for (day, inst), rows in cash.groupby(["day", "instrument_id"]):
        if front[day] != inst or not split.train_start <= day < split.sealed_start:
            continue
        grid = rows.set_index("minute")[_OHLC].reindex(range(CASH))
        if grid.iloc[:FIRST + 1].isna().any().any():
            continue
        close = grid["close"].ffill()
        for col in ("open", "high", "low"):
            grid[col] = grid[col].fillna(close)
        grid["close"] = close
        out[day] = grid.to_numpy(float)
    return out


def run(store: DataStore, raw: Path) -> dict[str, Any]:
    return {"evidence": "research_backtest", "sealed": "not read",
            "mes": report(load_mes(store), SPECS["MES"]),
            "nq": report(load_nq(raw), SPECS["NQ"])}
