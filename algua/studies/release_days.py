"""Release-day premium in MES (Savor and Wilson 2013), preregistered 2026-12-13.

Long one MES from the previous session's close (the 14:59 CT minute) to the close of every
trading day with a scheduled FOMC statement, CPI or Employment Situation release; back-to-back
event days are held through. The S&P history is ES before 2019-05-06, then MES, and the front
contract follows the CME roll calendar. A roll while held is traded at the close and pays both
sides. When the incoming contract has no close on the roll day (``ES.v.0`` shows one contract a
day), the next day is a gap: no position is held over it, because its return would cross
contracts. $0.60 commission plus one tick per side.

Protocol: ``docs/research/2026-12-13-faithful-tests-preregistration.md``.
"""

from bisect import bisect_left
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from algua.markets import rolls, views
from algua.markets.specs import RESEARCH, SPECS, Window
from algua.scoring.score import Daily, bp, summary, verdict
from algua.studies.auction_cycle import event_dates

RELEASES = ("fomc", "cpi", "nfp")
OPEN, CLOSE = (8 * 60 + 30, 8 * 60 + 35), (14 * 60 + 55, 15 * 60)


def contract_days(bars: pd.DataFrame) -> dict[date, dict[date, tuple[float, float]]]:
    """expiry -> day -> (cash open, cash close); a day needs both."""
    o = views.window(bars, *OPEN).groupby(["expiry", "day"])["open"].first()
    c = views.window(bars, *CLOSE).groupby(["expiry", "day"])["close"].last()
    both = pd.concat([o, c], axis=1, join="inner")
    out: dict[date, dict[date, tuple[float, float]]] = {}
    for (expiry, day), (op, cl) in both.iterrows():
        out.setdefault(expiry, {})[day] = (float(op), float(cl))
    return out


def front_days(prices, window: Window):
    """Front-contract (day, close, carry) rows and the gap days after an unpriced roll."""
    front = {}
    for day in sorted({d for p in prices.values() for d in p}):
        e = rolls.front_expiry(day)
        if window.train_start <= day < window.sealed and day in prices.get(e, {}):
            front[day] = e
    days = sorted(front)
    close = np.asarray([prices[front[d]][d][1] for d in days])
    carry, roll, gaps = close.copy(), np.zeros(len(days), bool), set()
    for i in range(len(days) - 1):
        nxt = front[days[i + 1]]
        if nxt != front[days[i]]:
            if days[i] in prices[nxt]:
                carry[i], roll[i] = prices[nxt][days[i]][1], True
            else:
                gaps.add(i + 1)
    return days, close, carry, roll, gaps


def simulate(close, carry, roll, hit: set[int], a: int, b: int):
    """Daily gross, cost, trades of days[a:b], flat into day one and out at the end."""
    spec = SPECS["MES"]
    gross, cost, trades, pos = np.zeros(b - a), np.zeros(b - a), 0, 0
    for i in range(a, b):
        ref = carry[i - 1] if i > a else close[a]
        if i > a:
            gross[i - a] = pos * (close[i] / carry[i - 1] - 1)
        target = int(i + 1 in hit) if i + 1 < b else 0
        sides = abs(target - pos) + (2 if roll[i] and pos and pos == target else 0)
        cost[i - a] = sides * spec.side_cost(ref)
        trades += bool(pos and target != pos)
        pos = target
    return gross, cost, trades


def run(raw: Path, cache: Path | None = None, window: Window = RESEARCH) -> dict[str, Any]:
    bars, prints = rolls.sp500(raw, window.sealed, cache)
    days, close, carry, roll, gaps = front_days(contract_days(bars), window)
    events = event_dates(RELEASES)
    hit = {i for i, d in enumerate(days) if d in events and i not in gaps}
    out: dict[str, Any] = {"roll_gaps": len(gaps)}
    val = bisect_left(days, window.validation_start)
    for part, (a, b) in {"train": (0, val), "validation": (val, len(days))}.items():
        gross, cost, trades = simulate(close, carry, roll, hit, a, b)
        active = np.asarray([i in hit and i > a for i in range(a, b)], bool)
        row = summary(Daily.of(days[a:b], gross, cost, active))
        row["trades"] = trades
        row["events_dropped_at_roll_gaps"] = sum(i in gaps and days[i] in events
                                                 for i in range(a, b))
        for kind in RELEASES:
            on = np.asarray([kind in events.get(days[i], ()) for i in range(a, b)], bool)
            row[f"gross_bp_{kind}"] = bp(gross[on & active])
        out[part] = row
    out["verdict"] = verdict(out["train"]["t"], out["validation"]["net_return"])
    return {"evidence": "research_backtest", "sealed": "not read", "results": out, "data": prints}
