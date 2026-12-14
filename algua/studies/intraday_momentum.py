"""Intraday momentum (Baltussen, Da, Lammers and Martens 2021), train years only.

Signal: the return from the previous close to 30 minutes before today's close. Trade: long the
last 30 minutes if it is positive, short if negative, every day. Closes are the paper's Table 1
times (New York). The front contract has the most volume in the 6.5 hours before the close;
prices are the last trade in the 10 minutes before each time point; the previous close is the
same contract's. One tick of slippage plus commission per side.

Write-up: ``docs/research/2026-12-14-intraday-momentum-cost-check.md``. Reads stop at the
validation start, so neither validation nor the sealed years are touched.

Known limitation, kept because this module reproduces the original diagnostic: the entry price
is the same print the signal is computed from (rule 1 wants the next bar), and the front contract
is chosen with volume up to the close, which includes the traded half hour. Do not copy either
pattern into a new study.
"""

from pathlib import Path
from typing import Any

import pandas as pd

from algua.markets import views
from algua.markets.minutes import Minutes, read
from algua.markets.specs import ET, SPECS, TRAIN_START, VALIDATION_START
from algua.scoring.score import Daily, summary, t_stat

CLOSES = {  # contract -> close, minutes after midnight New York time (paper, Table 1)
    "MNQ": 16 * 60, "ZN": 15 * 60, "6E": 15 * 60, "6J": 15 * 60,
    "CL": 14 * 60 + 30, "NG": 14 * 60 + 30, "GC": 13 * 60 + 30, "HG": 13 * 60,
}
SESSION = 390  # minutes of the volume window that picks the front contract


def market(minutes: Minutes, root: str) -> Daily:
    spec, close = SPECS[root], CLOSES[root]
    bars = views.localize(minutes, ET)
    bars = bars[(bars["day"] >= TRAIN_START) & (bars["day"] < VALIDATION_START)]
    fronts = views.front(bars, close - SESSION, close)
    at_close = views.last(bars, close - 10, close)
    entry = views.last(bars, close - 40, close - 30)
    prev = views.previous(at_close)
    gross, cost, active = [], [], []
    for key in fronts.items():
        c, e, p = at_close.get(key), entry.get(key), prev.get(key)
        trade = c is not None and e is not None and p is not None and pd.notna(p) and e != p
        side = (1 if e > p else -1) if trade else 0
        gross.append(side * (c - e) / e if trade else 0.0)
        cost.append(2 * spec.side_cost(e) if trade else 0.0)
        active.append(trade)
    return Daily.of(fronts.index, gross, cost, active)


def run(raw: Path, cache: Path | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    gross_risk, net_risk, fingerprints = {}, {}, {}
    for root in CLOSES:
        minutes = read(raw, SPECS[root].data, VALIDATION_START, cache)
        fingerprints[root] = minutes.fingerprint
        d = market(minutes, root)
        out[root] = summary(d)
        days = [day for day, a in zip(d.days, d.active, strict=True) if a]
        g, n = d.gross[d.active], d.net[d.active]
        scale = g.std(ddof=1)
        gross_risk[root] = pd.Series(g / scale, index=days)
        net_risk[root] = pd.Series(n / scale, index=days)
    g, n = pd.DataFrame(gross_risk).mean(axis=1), pd.DataFrame(net_risk).mean(axis=1)
    out["portfolio_equal_risk"] = {"days": len(g), "gross_t": t_stat(g), "net_t": t_stat(n)}
    return {"evidence": "research_backtest", "window": "train only", "results": out,
            "data": fingerprints}
