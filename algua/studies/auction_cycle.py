"""Treasury auction cycle in ZN (Lou, Yan and Zhang 2013), preregistered 2026-12-13.

Short one ZN from the close five ZN days before each 10-year auction, turn long at the
auction-day close, exit at the close five days after. The close is the front contract's last
trade in the 08:30-15:00 CT window (front = most volume in it); returns are within one contract.
$1.50 plus one tick per side; a roll while held pays both sides.

Protocol: ``docs/research/2026-12-13-faithful-tests-preregistration.md``.
"""

from csv import DictReader
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from algua.markets import views
from algua.markets.minutes import read
from algua.markets.specs import CT, RESEARCH, SPECS, Window
from algua.scoring.score import Daily, bp, score, verdict

EVENTS = Path(__file__).resolve().parents[1] / "futures" / "event_dates.csv"
CASH = (8 * 60 + 30, 15 * 60)
LEG = 5  # ZN trading days on each side of an auction


def event_dates(kinds: tuple[str, ...]) -> dict[date, set[str]]:
    out: dict[date, set[str]] = {}
    with EVENTS.open() as fh:
        for row in DictReader(fh):
            if row["event"] in kinds:
                out.setdefault(date.fromisoformat(row["date"]), set()).add(row["event"])
    return out


def positions(days: list[date], auctions: list[date]) -> np.ndarray:
    """Position held over each day's return: -1 for the five days up to the auction, +1 after."""
    pos = np.zeros(len(days), int)
    index = {d: i for i, d in enumerate(days)}
    for a in auctions:
        k = index.get(a)
        if k is not None:
            pos[max(k - LEG + 1, 0):k + 1] = -1
            pos[k + 1:k + 1 + LEG] = 1
    return pos


def daily(closes, auctions: list[date]) -> tuple[Daily, np.ndarray]:
    """``closes``: ``views.daily_close`` rows with a previous close."""
    days = list(closes.index)
    c, p = closes["close"].to_numpy(float), closes["prev_close"].to_numpy(float)
    inst = closes["instrument_id"].to_numpy()
    pos = positions(days, auctions)
    rolled = np.r_[False, inst[1:] != inst[:-1]]
    sides = np.abs(np.r_[pos[1:], 0] - pos) + np.where(rolled & (pos != 0), 2, 0)
    spec = SPECS["ZN"]
    cost = sides * np.asarray([spec.side_cost(x) for x in c])
    return Daily.of(days, pos * (c / p - 1), cost, pos != 0), pos


def run(raw: Path, cache: Path | None = None, window: Window = RESEARCH) -> dict[str, Any]:
    minutes = read(raw, "ZN", window.sealed, cache)
    bars = views.localize(minutes, CT)
    closes = views.daily_close(bars, *CASH)
    closes = closes[(closes.index >= window.train_start) & closes["prev_close"].notna()]
    d, pos = daily(closes, sorted(event_dates(("auction_10y",))))
    out: dict[str, Any] = score(d, window)
    for part, (a, b) in {"train": (window.train_start, window.validation_start),
                         "validation": (window.validation_start, window.sealed)}.items():
        keep = np.asarray([a <= x < b for x in d.days], bool)
        held = pos[keep]
        out[part]["legs"] = int(np.sum((held != 0) & (held != np.r_[0, held[:-1]])))
        out[part]["gross_bp_short_leg"] = bp(d.gross[keep][held < 0])
        out[part]["gross_bp_long_leg"] = bp(d.gross[keep][held > 0])
    out["verdict"] = verdict(out["train"]["t"], out["validation"]["net_return"])
    return {"evidence": "research_backtest", "sealed": "not read", "results": out,
            "data": {"ZN": minutes.fingerprint}}
