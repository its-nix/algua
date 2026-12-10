"""Choose screen v3's t bar from fake ideas of known edge (preregistered 2026-12-10).

``build_bank`` runs the unchanged minute simulator once for every (session, decision bar, side,
payoff, exit variant) and stores net R. A fake idea then draws its trades from the bank, so
thousands of them cost seconds. Each goes through ``screen_v3.judge``, the code real ideas use.
Protocol and cells: ``docs/research/2026-12-10-screen-v3-preregistration.md``.
"""

from dataclasses import dataclass
from datetime import date
from itertools import product
from pathlib import Path
from typing import Any

import numpy as np

from algua.futures import screen_v3 as v3
from algua.futures.continuation_real import _peers
from algua.futures.intraday_ideas import Candidate, _replay, _t

VERSION = "bank-v2"  # v2 restates costs at one index level (amendment 1)
BARS = tuple(range(30, 226, 15))
SIDES = (1, -1)
# stop, target, trail as percent of ADR; a missing target is placed out of reach.
PAYOFFS: dict[str, tuple[int, int | None, int | None]] = {
    "even": (25, 25, None), "double": (25, 50, None), "trend": (25, None, 50),
}
EXITS = ((1.0, 1.0), (2 / 3, 1.0), (1.5, 1.0), (1.0, 2 / 3), (1.0, 1.5))  # stop, target or trail
SIGNAL_VARIANTS = 4
FS, OVERLAPS, EDGES = (0.08, 0.3, 1.0), (0.3, 0.6, 0.9), (0.05, 0.10, 0.15, 0.20)
T_GRID = [round(1.0 + 0.05 * i, 2) for i in range(71)]  # 1.00 .. 4.50
SEALED_SESSIONS = 500
NULL_UPPER = 0.02


def _upper95(k: int, n: int) -> float:
    """One-sided 95% Clopper-Pearson upper bound on a pass rate."""
    from scipy.stats import beta

    return 1.0 if k == n else round(float(beta.ppf(0.95, k + 1, n - k)), 4)


@dataclass(frozen=True)
class Bank:
    days: list[date]
    adr: np.ndarray
    train: np.ndarray  # bool per day
    peer: np.ndarray  # matched random session of the same partition, as a day index
    r: np.ndarray  # days x bars x sides x payoffs x exits, net R (0 when unfilled)
    filled: np.ndarray

    def save(self, path: Path) -> None:
        np.savez_compressed(path, days=np.array([d.isoformat() for d in self.days]), adr=self.adr,
                            train=self.train, peer=self.peer, r=self.r, filled=self.filled)

    @classmethod
    def load(cls, path: Path) -> "Bank":
        with np.load(path) as z:
            return cls([date.fromisoformat(str(d)) for d in z["days"]], z["adr"], z["train"],
                       z["peer"], z["r"], z["filled"])


def _candidate(bars, i: int, side: int, payoff: str, exit_: int, adr: float) -> Candidate:
    stop, target, trail = PAYOFFS[payoff]
    by_stop, by_far = EXITS[exit_]
    ticks = max(round(stop * by_stop * adr / 100), v3.MIN_STOP)
    if target is None:  # out of reach, and above zero for a short
        assert trail is not None
        far = min(round(20 * adr), _t(bars[i].close) - 1)
        return Candidate(i, side, ticks, far, trail=max(round(trail * by_far * adr / 100), 1))
    return Candidate(i, side, ticks, max(round(target * by_far * adr / 100), v3.MIN_STOP))


def build_bank(sessions, split) -> Bank:
    ordered = sorted(sessions)
    ranges = [max(_t(b.high) for b in sessions[d]) - min(_t(b.low) for b in sessions[d])
              for d in ordered]
    sized = {d: a for k, d in enumerate(ordered) if (a := v3.adr(ranges[:k])) is not None}
    days = list(sized)
    parts = [split.partition(d) for d in days]
    if set(parts) - {"train", "validation"}:
        raise ValueError("the bank may only hold train and validation sessions")
    index = {d: i for i, d in enumerate(days)}
    peer = np.zeros(len(days), dtype=int)
    for part in set(parts):
        members = [d for d, p in zip(days, parts, strict=True) if p == part]
        for day, other in _peers(members).items():
            peer[index[day]] = index[other]
    shape = (len(days), len(BARS), len(SIDES), len(PAYOFFS), len(EXITS))
    r, filled = np.zeros(shape, dtype=np.float32), np.zeros(shape, dtype=bool)
    cells = list(product(enumerate(BARS), enumerate(SIDES), enumerate(PAYOFFS), range(len(EXITS))))
    for d, day in enumerate(days):
        for (b, i), (s, side), (p, payoff), e in cells:
            c = _candidate(sessions[day], i, side, payoff, e, sized[day])
            episode = _replay(VERSION, sessions[day], c)
            if episode.entry is not None:
                filled[d, b, s, p, e] = True
                r[d, b, s, p, e] = v3.net_r(episode, c.stop)
    return Bank(days, np.array([sized[d] for d in days]), np.array([p == "train" for p in parts]),
                peer, r, filled)


class Payoff:
    """One payoff's outcomes, with the side that did better at the base exit listed first."""

    def __init__(self, bank: Bank, name: str):
        p = list(PAYOFFS).index(name)
        r, filled = bank.r[:, :, :, p], bank.filled[:, :, :, p]
        worse_first = r[:, :, 0, 0] < r[:, :, 1, 0]
        order = np.where(worse_first[:, :, None], [1, 0], [0, 1])[:, :, :, None]
        self.r = np.take_along_axis(r, order, axis=2)
        self.filled = np.take_along_axis(filled, order, axis=2)
        # The control takes the same clock side on the peer session, not that session's better side.
        self.control = np.take_along_axis(r[bank.peer], order, axis=2)
        mean = self.r[bank.train].mean(axis=(0, 1), dtype=float)
        self.better, self.worse = mean[0], mean[1]  # per exit

    def q(self, edge: float, exits: slice = slice(0, 1)) -> float:
        """Chance of the better side at which the best of ``exits`` nets ``edge`` R per signal."""
        gap = self.better[exits] - self.worse[exits]
        return float(((edge - self.worse[exits]) / gap).min())


def _plan(rng, n: int, f: float, q: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per session: trade or not, decision bar, and 0 for the better side or 1 for the worse."""
    return rng.random(n) < f, rng.integers(0, len(BARS), n), (rng.random(n) >= q).astype(int)


def fake_idea(pay: Payoff, bank: Bank, calendar: v3.Calendar, f: float, q: float, overlap: float,
              rng) -> tuple[float, dict[str, bool], bool]:
    """(train t, checks, exam passed) for one fake idea and an imitated sealed window."""
    n = len(bank.days)
    rows = np.arange(n)
    base = _plan(rng, n, f, q)
    plans = [(base, e) for e in range(len(EXITS))]
    for _ in range(SIGNAL_VARIANTS):
        keep, fresh = rng.random(n) < overlap, _plan(rng, n, f, q)
        on, bar, side = (np.where(keep, a, b) for a, b in zip(base, fresh, strict=True))
        plans.append(((on, bar, side), 0))
    daily = np.stack([pay.r[rows, bar, side, e] * on for (on, bar, side), e in plans]).astype(float)
    control = np.array([(pay.control[rows, bar, side, e] * on)[bank.train].sum()
                        for (on, bar, side), e in plans])
    trades = np.array([(pay.filled[rows, bar, side, e] & on)[bank.train].sum()
                       for (on, bar, side), e in plans])
    best, t, checks = v3.judge(daily[:, bank.train], control, trades, calendar)
    if best is None:
        return t, checks, False
    mine = daily[best]
    drawn = rng.integers(0, n, SEALED_SESSIONS)
    on, bar, side = _plan(rng, SEALED_SESSIONS, f, q)
    sealed = (pay.r[drawn, bar, side, plans[best][1]] * on).astype(float)
    result = v3.exam((n, float(mine.sum()), float((mine**2).sum())), sealed)
    return t, checks, bool(result["passed"])


def calibrate(bank: Bank, null_runs: int = 2000, power_runs: int = 1000) -> dict[str, Any]:
    """Every preregistered cell, T* by the preregistered rule, and the power at T*."""
    days = [d for d, is_train in zip(bank.days, bank.train, strict=True) if is_train]
    calendar = v3.Calendar.of(days, bank.adr[bank.train])
    cells: list[dict[str, Any]] = []
    for p, name in enumerate(PAYOFFS):
        pay = Payoff(bank, name)
        for (i, f), (j, overlap), (k, edge) in product(
            enumerate(FS), enumerate(OVERLAPS), enumerate((None, *EDGES))
        ):
            q = pay.q(0.0, slice(None)) if edge is None else pay.q(edge)
            if not 0 <= q <= 1:
                raise ValueError(f"edge {edge} is out of reach for payoff {name} (q={q:.3f})")
            runs = null_runs if edge is None else power_runs
            out = [fake_idea(pay, bank, calendar, f, q, overlap,
                             np.random.default_rng([20261210, p, i, j, k, s])) for s in range(runs)]
            cells.append({"payoff": name, "f": f, "overlap": overlap, "edge": edge, "q": q,
                          "out": out})
    nulls = [c for c in cells if c["edge"] is None]

    def passes(cell, t: float) -> int:
        return sum(tt >= t and all(checks.values()) for tt, checks, _ in cell["out"])

    t_star = next((t for t in T_GRID if all(
        _upper95(passes(c, t), len(c["out"])) <= NULL_UPPER for c in nulls)), None)
    return {"version": VERSION, "t_star": t_star, "train_sessions": len(days),
            "sessions": len(bank.days), "cells": [_row(c, t_star, passes) for c in cells]}


def _row(cell: dict[str, Any], t_star: float | None, passes) -> dict[str, Any]:
    out, n = cell["out"], len(cell["out"])
    names = [k for k in max((checks for _, checks, _ in out), key=len)]
    row = {k: cell[k] for k in ("payoff", "f", "overlap", "edge")} | {
        "q": round(cell["q"], 4), "runs": n,
        "median_t": round(float(np.median([t for t, _, _ in out])), 2),
        "check_pass_rate": {k: round(sum(c.get(k, False) for _, c, _ in out) / n, 3)
                            for k in names},
    }
    if t_star is not None:
        k = passes(cell, t_star)
        row |= {"t_pass_rate": round(sum(t >= t_star for t, _, _ in out) / n, 3),
                "screen_pass_rate": round(k / n, 4), "screen_upper95": _upper95(k, n),
                "pipeline_pass_rate": round(sum(
                    t >= t_star and all(c.values()) and won for t, c, won in out) / n, 4)}
    return row
