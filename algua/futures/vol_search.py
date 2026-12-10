"""Score one idea in equal risk: ADR-sized distances, at most nine settings, daily R per setting.

The minute simulator, the one-position rule and the matched random-time control are those of
``intraday_ideas``; this module changes only units and sizes. Ideas written in fixed ticks are
converted by the one committed formula (``screen_v3.from_legacy``), field by field, where the base
setting always emits the same distance. Distances a rule already scales are left alone. The control
trades the same clock minute and side on the peer session, resized to the peer's own ADR.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

import numpy as np

from algua.futures import screen_v3 as v3
from algua.futures.continuation_real import _peers
from algua.futures.intraday_ideas import Candidate, Params, _replay, _t, exit_problem
from algua.futures.intraday_search import Context, SearchRule

ROW = "vol-search-v2"  # v2 restates costs at one index level
DISTANCES = ("stop", "target", "trail", "breakeven")


@dataclass(frozen=True)
class Scored:
    """Train then validation sessions in date order; one row per setting."""

    grid: list[Params]
    days: list[date]
    train: np.ndarray  # bool per day
    adr: np.ndarray
    daily: np.ndarray  # settings x days, net R
    control: np.ndarray  # settings x days, net R of the matched random entries
    trades: np.ndarray  # settings x days, filled trades
    converted: tuple[str, ...]  # distances resized from fixed ticks
    errors: dict[int, str]  # settings that raised; their rows are zero


def fixed_distances(candidates: Iterable[Candidate]) -> tuple[str, ...]:
    """Distances that never vary across the base setting's train candidates."""
    found = list(candidates)
    return tuple(name for name in DISTANCES
                 if len(values := {getattr(c, name) for c in found}) == 1 and None not in values)


def _scaled(c: Candidate, names: Iterable[str], scale) -> Candidate:
    changes: dict[str, Any] = {n: scale(getattr(c, n)) for n in names
                               if getattr(c, n) is not None}
    return replace(c, **changes)


def _net_r(bars, c: Candidate, restate: bool = True) -> tuple[float, Any]:
    # A short's target must stay above zero: cap it just inside the entry price.
    c = replace(c, target=min(c.target, _t(bars[c.index].close) - 1))
    episode = _replay(ROW, bars, c)
    return v3.net_r(episode, c.stop, restate), episode


def _episodes(candidates, bars, adr: float, converted, restate: bool = True):
    """Each admitted candidate at its final size, with its R and episode: one position at a time."""
    available = bars[0].start
    for raw in candidates:
        if raw.stop <= 0 or raw.target <= 0 or exit_problem(raw, len(bars)):
            continue
        if bars[raw.index].end < available:
            continue
        c = _scaled(raw, converted, lambda v: v3.from_legacy(v, adr))
        r, episode = _net_r(bars, c, restate)
        available = episode.terminal_at
        yield c, r, episode


def _session(candidates, bars, peer, adr: float, peer_adr: float, converted):
    net = control = 0.0
    fills = 0
    for c, r, episode in _episodes(candidates, bars, adr, converted):
        there = _scaled(c, DISTANCES, lambda v: max(round(v * peer_adr / adr), v3.MIN_STOP))
        net += r
        control += _net_r(peer, there)[0]
        fills += episode.entry is not None
    return net, control, fills


def score(sessions, split, rule: SearchRule, params: Params, ctx: dict[date, Context]) -> Scored:
    sized = {d: a for d in sorted(sessions) if (a := ctx[d].adr) is not None}
    days = list(sized)
    parts = [split.partition(d) for d in days]
    if set(parts) - {"train", "validation"}:
        raise ValueError("only train and validation sessions may be scored")
    peers: dict[date, date] = {}
    for part in set(parts):
        peers |= _peers([d for d, p in zip(days, parts, strict=True) if p == part])
    train = np.array([p == "train" for p in parts])
    grid = v3.settings(params)
    shape = (len(grid), len(days))
    daily, control = np.zeros(shape), np.zeros(shape)
    trades = np.zeros(shape, dtype=int)
    errors: dict[int, str] = {}
    converted: tuple[str, ...] = ()
    for k, setting in enumerate(grid):
        try:
            found = [rule(sessions[d], ctx[d], dict(setting)) for d in days]
            if k == 0:
                converted = fixed_distances(
                    c for cs, t in zip(found, train, strict=True) if t for c in cs)
            for i, (d, cs) in enumerate(zip(days, found, strict=True)):
                if cs:
                    daily[k, i], control[k, i], trades[k, i] = _session(
                        cs, sessions[d], sessions[peers[d]], sized[d], sized[peers[d]], converted)
        except Exception as exc:  # noqa: BLE001 - a setting that cannot run counts as a loser
            if k == 0:
                raise
            errors[k] = f"{type(exc).__name__}: {exc}"[:200]
            daily[k] = control[k] = trades[k] = 0
    return Scored(grid, days, train, np.array([sized[d] for d in days]), daily, control, trades,
                  converted, errors)


def sealed_exam(sessions, days: list[date], rule: SearchRule, params: Params,
                ctx: dict[date, Context], converted: Iterable[str]) -> tuple[np.ndarray, int]:
    """Judge only: one setting's daily R at actual costs on ``days``, and its filled trades."""
    daily, fills = np.zeros(len(days)), 0
    for i, d in enumerate(days):
        adr = ctx[d].adr
        if adr is None:
            raise ValueError(f"{d}: no {v3.ADR_DAYS} prior sessions to size by")
        for _, r, episode in _episodes(rule(sessions[d], ctx[d], dict(params)), sessions[d], adr,
                                       converted, restate=False):
            daily[i] += r
            fills += episode.entry is not None
    return daily, fills


def verdict(s: Scored, regime: str | None = None) -> dict[str, Any]:
    """Every screen v3 check but the t bar on one scored idea; validation is only reported."""
    on = s.train
    calendar = v3.Calendar.of([d for d, t in zip(s.days, on, strict=True) if t], s.adr[on])
    best, t, checks = v3.judge(s.daily[:, on], s.control[:, on].sum(axis=1),
                               s.trades[:, on].sum(axis=1), calendar, regime)
    if best is None:
        return {"checks": checks, "params": None}
    mine = s.daily[best]
    return {
        "checks": checks, "params": s.grid[best], "converted": list(s.converted),
        "train_t": t, "train_r": round(float(mine[on].sum()), 1),
        "train_trades": int(s.trades[best, on].sum()),
        "r_per_trade": round(float(mine[on].sum()) / int(s.trades[best, on].sum()), 4),
        "control_r": round(float(s.control[best, on].sum()), 1),
        "others_positive": round(float((np.delete(s.daily[:, on].sum(axis=1), best) > 0).mean()), 2)
        if len(s.daily) > 1 else None,
        "train_r_without_best_days": round(v3.without_best_days(mine[on]), 1),
        "validation_r": round(float(mine[~on].sum()), 1),
        # What the final exam needs from research: sessions, sum, sum of squares.
        "research": [len(mine), float(mine.sum()), float((mine**2).sum())],
    }
