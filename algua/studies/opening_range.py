"""Zarattini and Aziz 5-minute opening-range breakout on MES and NQ (preregistered 2026-12-13).

The first 5-minute candle of the cash session picks the side (green long, red short, flat no
trade). Entry at the 08:35 CT open, stop at the far end of that candle, target 10 times the risk,
otherwise out at the 14:59 CT close. A minute touching both stop and target counts as the stop.
Each day's net P&L is divided by one contract's notional at entry; t is over every session. Costs:
commission plus one tick per side, and one more tick on a stop.

MES: the S&P history on the roll calendar, complete 390-minute cash sessions only. NQ: the
contract with the most cash-window volume, gaps carried forward (priced as the micro, $2 a point).
Protocol: ``docs/research/2026-12-13-orb-reproduction-preregistration.md``.
"""

from datetime import date
from math import sqrt
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np

from algua.markets import rolls, views
from algua.markets.minutes import read
from algua.markets.specs import CT, RESEARCH, SPECS, Spec, Window
from algua.scoring.score import Daily, coin_share, score, t_stat

CASH, OPEN, FIRST, TARGET_R = 390, 8 * 60 + 30, 5, 10
COINS, SEED = 200, 20261213
_OHLC = ["open", "high", "low", "close"]


class Trade(NamedTuple):
    side: int
    entry: float
    exit: float
    risk: float
    stopped: bool


def trade(bars: np.ndarray, side: int | None = None) -> Trade | None:
    """The day's trade from a (minutes, 4) OHLC array; ``side`` overrides the candle."""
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


def daily(days: list[date], sessions: list[np.ndarray], spec: Spec, sides=None):
    """The Daily series and each trade's result in R."""
    n = len(sessions)
    gross, cost, r = np.zeros(n), np.zeros(n), np.full(n, np.nan)
    for i, bars in enumerate(sessions):
        side = None if sides is None else int(sides[i])
        tr = None if side == 0 else trade(bars, side)
        if tr is None:
            continue
        move = tr.side * (tr.exit - tr.entry)
        cost[i] = 2 * spec.side_cost(tr.entry) + (spec.tick / tr.entry if tr.stopped else 0.0)
        gross[i] = move / tr.entry
        r[i] = (move - cost[i] * tr.entry) / tr.risk
    return Daily.of(days, gross, cost, ~np.isnan(r)), r


def mes_sessions(raw: Path, window: Window, cache: Path | None):
    bars, prints = rolls.sp500(raw, window.sealed, cache)
    cash = views.window(rolls.calendar_front(bars), OPEN, OPEN + CASH)
    out = {}
    for day, rows in cash.groupby("day"):
        if window.train_start <= day < window.sealed and len(rows) == CASH \
                and (rows["volume"] > 0).all():
            out[day] = rows[_OHLC].to_numpy(float)
    return out, prints


def nq_sessions(raw: Path, window: Window, cache: Path | None):
    minutes = read(raw, "NQ", window.sealed, cache)
    bars = views.localize(minutes, CT)
    cash = views.window(bars, OPEN, OPEN + CASH).assign(m=lambda f: f["minute"] - OPEN)
    fronts = views.front(bars, OPEN, OPEN + CASH)
    out = {}
    for (day, inst), rows in cash.groupby(["day", "instrument_id"]):
        if fronts[day] != inst or not window.train_start <= day < window.sealed:
            continue
        grid = rows.set_index("m")[_OHLC].reindex(range(CASH))
        if grid.iloc[:FIRST + 1].isna().any().any():
            continue
        close = grid["close"].ffill()
        for col in ("open", "high", "low"):
            grid[col] = grid[col].fillna(close)
        grid["close"] = close
        out[day] = grid.to_numpy(float)
    return out, {"NQ": minutes.fingerprint}


def report(sessions: dict[date, np.ndarray], spec: Spec, window: Window = RESEARCH,
           coins: int = COINS) -> dict[str, Any]:
    days = sorted(sessions)
    bars = [sessions[d] for d in days]
    d, r = daily(days, bars, spec)
    out: dict[str, Any] = {"sessions": len(days), **score(d, window)}
    for part, (a, b) in {"train": (window.train_start, window.validation_start),
                         "validation": (window.validation_start, window.sealed)}.items():
        keep = np.asarray([a <= x < b for x in days], bool)
        rr = r[keep & d.active]
        net = d.net[keep]
        out[part]["trades"] = int(len(rr))
        out[part]["mean_r"] = round(float(rr.mean()), 3) if len(rr) else None
        out[part]["win_rate"] = round(float((rr > 0).mean()), 3) if len(rr) else None
        sd = net.std(ddof=1) if len(net) > 1 else 0.0
        out[part]["sharpe"] = round(float(net.mean() / sd * sqrt(252)), 3) if sd > 0 else None
    train = [i for i, x in enumerate(days) if window.train_start <= x < window.validation_start]
    eligible = np.asarray([trade(x) is not None for x in bars], bool)
    tdays, tbars = [days[i] for i in train], [bars[i] for i in train]
    coin_ts = []
    for k in range(coins):
        sides = np.random.default_rng(SEED + k).choice([-1, 1], len(bars)) * eligible
        coin_ts.append(t_stat(daily(tdays, tbars, spec, sides[train])[0].net))
    out["coin_runs"] = coins
    out["coin_share_reaching_train_t"] = coin_share(out["train"]["t"], coin_ts)
    return out


def run(raw: Path, cache: Path | None = None, window: Window = RESEARCH) -> dict[str, Any]:
    mes, mes_prints = mes_sessions(raw, window, cache)
    nq, nq_prints = nq_sessions(raw, window, cache)
    return {"evidence": "research_backtest", "sealed": "not read",
            "results": {"mes": report(mes, SPECS["MES"], window),
                        "nq": report(nq, SPECS["MNQ"], window)},
            "data": {**mes_prints, **nq_prints}}
