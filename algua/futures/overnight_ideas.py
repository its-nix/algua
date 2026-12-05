"""Multi-day MES holding ideas on real front-contract daily bars (train/validation only).

Daily bar per front contract: cash open = open of the 08:30 CT minute, cash close = close of the
14:59 CT minute (first/last bar within 5 minutes if that minute printed nothing; a day with
neither, e.g. an early close, is skipped and its minutes fall into the next day's window).
Returns are taken within one contract. On a roll the old contract is closed and the next one
opened at the 15:00 close of the last day before the roll date; both sides pay costs. Costs per
contract and side: $0.60 commission + 1 tick ($1.25) slippage. One contract, $5 per point.
Sealed dates are never read (every read is cut at the sealed start, 00:00 CT).

PREREGISTERED (2026-12-06, before any result was seen; neighbours are +/-20% of each number):
  (a) time-series momentum (Moskowitz, Ooi, Pedersen 2012): sign of the past N=60-day return,
      rebalanced daily; neighbours N=48, 72. Modes: long/short (base) and long/flat.
  (b) moving-average trend: fast MA 20 vs slow MA 100 of the ratio-adjusted close index;
      neighbours fast 16/24, slow 80/120. Modes: long/short (base) and long/flat.
  (c) overnight drift: long from the 15:00 CT close to the next 08:30 CT open, flat intraday.
      No numeric parameter, so no neighbours.
  (d) short-term reversal: fade the sign of the past L=5-day return, decided every H=5 days and
      held H days; neighbours L=4/6, H=4/6, plus a daily-rebalanced H=1 variant.
Judged on train; validation only confirms. Benchmarks (not ideas): buy-and-hold long and the
intraday-only long complement of (c). A long-biased rule must beat buy-and-hold to count.
Risk overlay (reported separately, never tuned): flatten for the rest of the 15:00->15:00 day at
a $400 marked loss; halt for the rest of the partition at a $1,500 drawdown from the peak.
"""

from bisect import bisect_left
from collections.abc import Callable
from datetime import UTC, date, datetime, time
from math import sqrt
from statistics import median
from typing import Any, NamedTuple

import numpy as np
import pandas as pd

from algua.data.models import Dataset
from algua.data.store import DataStore
from algua.futures.continuation import CT
from algua.futures.continuation_real import SPLIT
from algua.futures.history_crosswalk import _contracts
from algua.futures.price_partitions import PartitionDates

POINT_USD, SIDE_COST = 5.0, 0.60 + 1.25
DAY_LOSS, HALT_DD = 400.0, 1500.0
WARMUP = 121  # the slowest signal (slow MA 120) needs 120 returns before day one of scoring
_OPEN, _CLOSE, _END = time(8, 30), time(14, 59), time(15)
Minutes = dict[str, tuple[np.ndarray, ...]]  # symbol -> (ns, open, high, low)
Signal = Callable[[np.ndarray, int], tuple[int, int]]  # (overnight, intraday) position of day i


class Day(NamedTuple):
    day: date
    symbol: str
    open: float
    close: float
    roll_close: float | None  # next contract's close today, when the front changes tomorrow

    @property
    def carry(self) -> float:  # the close tomorrow's position is measured from
        return self.close if self.roll_close is None else self.roll_close


def _ns(day: date, at: time) -> int:
    return int(pd.Timestamp(datetime.combine(day, at, CT)).value)


def daily_prices(frame: pd.DataFrame) -> dict[date, tuple[float, float]]:
    """(cash open, cash close) per Chicago date of one contract's minute bars."""
    ct = frame.index.tz_convert(CT)
    out = {}
    for day, rows in frame.groupby(ct.date):
        clock = rows.index.tz_convert(CT).time
        opens = rows[(clock >= _OPEN) & (clock < time(8, 35))]
        closes = rows[(clock >= time(14, 55)) & (clock <= _CLOSE)]
        if len(opens) and len(closes):
            out[day] = (float(opens["open"].iloc[0]), float(closes["close"].iloc[-1]))
    return out


def front_days(prices: dict[str, dict[date, tuple[float, float]]], split: PartitionDates):
    """Ordered front-contract days before the sealed start, with roll closes filled in."""
    ordered = sorted(_contracts(), key=lambda c: c.roll_date)
    front = {}
    for day in sorted({d for p in prices.values() for d in p}):
        c = next((c for c in ordered if day < c.roll_date), None)
        if c and split.train_start <= day < split.sealed_start and day in prices.get(c.symbol, {}):
            front[day] = c.symbol
    keys, days = sorted(front), []
    for day, nxt in zip(keys, [*keys[1:], None], strict=True):
        roll = None
        if nxt is not None and front[nxt] != front[day]:
            if day not in prices[front[nxt]]:
                raise ValueError(f"no {front[nxt]} close on {day} to roll into")
            roll = prices[front[nxt]][day][1]
        days.append(Day(day, front[day], *prices[front[day]][day], roll))
    return days


def load(store: DataStore, split: PartitionDates = SPLIT) -> tuple[list[Day], Minutes]:
    cutoff = datetime.combine(split.sealed_start, time(0), CT).astimezone(UTC)
    known = {c.symbol for c in _contracts()}
    prices, minutes = {}, {}
    for record in store.list_snapshots(Dataset.BARS):
        sym = record.symbols[0]
        meta = record.metadata.source_metadata or {}
        if meta.get("normalization") != "mes-ohlcv-1m/v1" or sym not in known:
            continue
        frame = store.read_bars(record.snapshot_id, end=cutoff)
        if not frame.empty:
            prices[sym] = daily_prices(frame)
            ohl = (frame[k].to_numpy(float) for k in ("open", "high", "low"))
            minutes[sym] = (frame.index.asi8, *ohl)
    return front_days(prices, split), minutes


def _index(days: list[Day]) -> np.ndarray:
    """Ratio-adjusted close index: each return is measured within one contract."""
    ret = [d.close / p.carry - 1 for p, d in zip(days, days[1:], strict=False)]
    return np.cumprod(1 + np.asarray([0.0, *ret]))


def _sided(s: int, flat: bool) -> tuple[int, int]:
    return (max(s, 0),) * 2 if flat else (s, s)


def momentum(n: int, flat: bool) -> Signal:
    return lambda ix, i: _sided(int(np.sign(ix[i - 1] / ix[i - 1 - n] - 1)) if i > n else 0, flat)


def trend(fast: int, slow: int, flat: bool) -> Signal:
    def f(ix, i):
        s = int(np.sign(ix[i - fast : i].mean() - ix[i - slow : i].mean())) if i > slow else 0
        return _sided(s, flat)

    return f


def reversal(lookback: int, hold: int) -> Signal:
    def f(ix, i):  # decided on every hold-th day, held until the next decision
        a = i - i % hold
        s = -int(np.sign(ix[a - 1] / ix[a - 1 - lookback] - 1)) if a > lookback else 0
        return s, s

    return f


def constant(on: int, intraday: int) -> Signal:
    return lambda ix, i: (on, intraday)


def _breach(mins, lo: int, hi: int, side: int, ref: float, budget: float):
    """Fill of the first minute in [lo, hi) ns whose adverse extreme loses `budget` USD."""
    ns, o, h, low = mins
    a, b = np.searchsorted(ns, lo), np.searchsorted(ns, hi)
    level = ref - side * max(budget, 0.0) / POINT_USD
    hit = low[a:b] <= level if side > 0 else h[a:b] >= level
    if not hit.any():
        return None
    j = a + int(hit.argmax())
    return min(o[j], level) if side > 0 else max(o[j], level)


class _Book:
    """Per-trade P&L: a trade runs from entry to exit; a roll pays both sides but continues it."""

    def __init__(self) -> None:
        self.trades: list[float] = []
        self.open = 0.0

    def trade(self, old: int, new: int, roll: bool = False) -> float:
        if old == new:
            cost = 2 * SIDE_COST if roll and old else 0.0
            self.open -= cost
            return cost
        if old:
            self.trades.append(self.open - SIDE_COST)
        self.open = -SIDE_COST if new else 0.0
        return SIDE_COST * (bool(old) + bool(new))


def simulate(days: list[Day], ix, signal: Signal, start: int, stop: int, mins=None) -> dict:
    """Score days[start:stop], flat into day one; `mins` arms the $400/day and $1,500 limits.

    A day runs from the previous 15:00 CT close to this one: overnight leg, trade at the 08:30
    open into the intraday position, intraday leg, then the close trade (and roll) for tomorrow.
    """
    book, pnl, gaps = _Book(), [], []
    pos, equity, peak, halted, cuts, halt_day = 0, 0.0, 0.0, False, 0, None
    for i in range(start, stop):
        d, day, cut = days[i], 0.0, False
        if i > start:
            p = days[i - 1]
            if pos:
                gaps.append(pos * (d.open - p.carry) * POINT_USD)
            legs = [
                (p.carry, d.open, _ns(p.day, _END), _ns(d.day, _OPEN)),
                (d.open, d.close, _ns(d.day, _OPEN), _ns(d.day, _END)),
            ]
            for k, (ref, px, lo, hi) in enumerate(legs):
                if k == 1:
                    target = 0 if cut or halted else signal(ix, i)[1]
                    day -= book.trade(pos, target)
                    pos = target
                if not pos:
                    continue
                to_halt, to_flat = equity + day - (peak - HALT_DD), DAY_LOSS + day
                budget = min(to_halt, to_flat)
                hit = _breach(mins[d.symbol], lo, hi, pos, ref, budget) if mins else None
                move = pos * ((px if hit is None else hit) - ref) * POINT_USD
                day += move
                book.open += move
                if hit is not None:
                    halted, cut, cuts = halted or to_halt <= to_flat, True, cuts + 1
                    halt_day = halt_day or (str(d.day) if halted else None)
                    day -= book.trade(pos, 0)
                    pos = 0
        target = signal(ix, i + 1)[0] if i + 1 < stop and not halted else 0
        day -= book.trade(pos, target, roll=d.roll_close is not None)
        pos, equity = target, equity + day
        peak = max(peak, equity)
        pnl.append(day)
    return dict(pnl=pnl, gaps=gaps, trades=book.trades, halted=halt_day, cuts=cuts)


def report(days: list[Day], run: dict, bench: list[float]) -> dict[str, Any]:
    pnl, b, trades = np.asarray(run["pnl"]), np.asarray(bench), run["trades"]
    curve = np.cumsum(pnl)
    dd = float(np.max(np.maximum.accumulate(np.maximum(curve, 0)) - curve, initial=0.0))
    by_year = pd.Series(pnl, index=[d.day.year for d in days]).groupby(level=0).sum()
    sd, beta = pnl.std(ddof=1), np.cov(pnl, b)[0, 1] / b.var(ddof=1) if b.var() else 0.0
    halts, top = 0, 0.0  # separate $1,500 drawdowns if each halt were restored at once
    for value in curve:
        halts, top = (halts + 1, value) if top - value >= HALT_DD else (halts, max(top, value))
    return {
        "days": len(pnl),
        "net_usd": round(float(pnl.sum()), 2),
        "trades": len(trades),
        "win_rate": round(sum(t > 0 for t in trades) / len(trades), 3) if trades else None,
        "sharpe": round(float(pnl.mean() / sd * sqrt(252)), 3) if sd > 0 else 0.0,
        "max_dd_usd": round(dd, 2),
        "worst_overnight_gap_usd": round(min(run["gaps"], default=0.0), 2),
        "days_loss_over_400": int((pnl < -DAY_LOSS).sum()),
        "halts_if_restored": halts,
        "beta_to_buy_hold": round(float(beta), 3),
        "excess_over_buy_hold_usd": round(float(pnl.sum() - b.sum()), 2),
        "net_usd_by_year": {str(y): round(float(v), 2) for y, v in by_year.items()},
        "halted_on": run["halted"],
        "limit_cuts": run["cuts"],
    }


# Each group is [preregistered base, *its +/-20% neighbours]; the plateau check is per group.
_MA = ((20, 100), (16, 100), (24, 100), (20, 80), (20, 120))
_REV = [[dict(lookback=lb, hold=h) for lb, h in ((5, 5), (4, 5), (6, 5), (5, 4), (5, 6))]]
IDEAS: dict[str, tuple[Callable[..., Signal], list[list[dict[str, Any]]]]] = {
    "a_tsmom": (momentum, [[dict(n=n, flat=f) for n in (60, 48, 72)] for f in (False, True)]),
    "b_ma_trend": (trend, [[dict(fast=a, slow=s, flat=f) for a, s in _MA] for f in (False, True)]),
    "c_overnight": (constant, [[dict(on=1, intraday=0)]]),
    "d_reversal": (reversal, [*_REV, [dict(lookback=5, hold=1)]]),
}
BENCHMARKS = {"buy_hold": constant(1, 1), "intraday_only_long": constant(0, 1)}
_LIMITED = ("net_usd", "sharpe", "max_dd_usd", "halted_on", "limit_cuts", "days_loss_over_400")


def evaluate(days: list[Day], mins: Minutes | None, split: PartitionDates = SPLIT):
    ix = _index(days)
    val = bisect_left([d.day for d in days], split.validation_start)
    parts = {"train": (WARMUP, val), "validation": (val, len(days))}
    hold = BENCHMARKS["buy_hold"]
    bench = {p: simulate(days, ix, hold, a, b)["pnl"] for p, (a, b) in parts.items()}

    def score(signal: Signal) -> dict[str, Any]:
        out = {}
        for part, (a, b) in parts.items():
            out[part] = report(days[a:b], simulate(days, ix, signal, a, b), bench[part])
            if mins is not None:
                capped = report(days[a:b], simulate(days, ix, signal, a, b, mins), bench[part])
                out[part]["with_limits"] = {k: capped[k] for k in _LIMITED}
        return out

    ideas, variants = {}, 0
    for name, (make, grid) in IDEAS.items():
        ideas[name] = [[{"params": p, "partitions": score(make(**p))} for p in g] for g in grid]
        for rows in ideas[name]:
            variants += len(rows)
            for part in parts:
                net, *others = (r["partitions"][part]["net_usd"] for r in rows)
                rows[0]["partitions"][part]["plateau"] = bool(others) and (
                    sum(v > 0 for v in others) >= 0.8 * len(others) and median(others) >= 0.5 * net
                )
    windows = {p: [str(days[a].day), str(days[b - 1].day)] for p, (a, b) in parts.items()}
    benchmarks = {name: score(sig) for name, sig in BENCHMARKS.items()}
    return dict(windows=windows, ideas=ideas, benchmarks=benchmarks, variants_scored=variants)


def run(store: DataStore) -> dict[str, Any]:
    days, mins = load(store)
    return {"evidence": "research_backtest", "sealed": "not read", **evaluate(days, mins)}
