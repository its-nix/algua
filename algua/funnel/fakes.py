"""Worthless ideas through the real funnel: how often does luck pass the screen?

Protocol: ``docs/research/2026-12-16-funnel-fake-ideas-preregistration.md``. A fake idea trades the
real research panel with a coin for its side. Each trade's result is replaced by half the
difference between its side and the other side, before costs, so its expected profit is exactly
zero after costs whatever fix is applied. Its refiner always takes the best-looking fix.
"""

import json
import os
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from algua.funnel.attacks import DELAY, SHOWN, Attacked, Attacks, coin_runs, delayed
from algua.funnel.engine import Trade, gross_r, net_r
from algua.funnel.fixes import NAMES, refine
from algua.funnel.panel import Panel, index
from algua.funnel.score import TWO_R, Day, Rule, Score, Scorer
from algua.funnel.steps import (
    RESEARCH,
    TRAINING,
    first_test,
    judge_fix,
    nearby,
    screen,
)
from algua.markets.specs import GROUPS, TRADED
from algua.scoring.exam import exam

SEED = 20261216
OFTEN = (0.1, 0.3, 1.0)
# Stop and target, percent of the average range, all at least 2R since funnel-3 (2026-12-19). The
# published fake-idea runs (2026-12-16) drew ((25, 25), (25, 50), (15, 60)); MAX_FIXES and LUCK
# in flow.py come from that grid.
SIZES = ((20, 40), (25, 50), (15, 60))
DAY, WHOLE = (index(8, 30), index(14)), (0, index(14))
SIGNAL = ("threshold", 1)
ROUNDS = 3
PER_CELL = 100_000  # seeds set aside for each cell
SEALED_SESSIONS = 500


@lru_cache(10_000)
def _coins(seed: int, day: int, hours: tuple[int, int]) -> tuple[int, list[float], list[int]]:
    """One day's side, and each market's signal strength and minute."""
    rng = np.random.default_rng([SEED, seed, day])
    side = 1 if rng.random() < 0.5 else -1
    return (side, rng.exponential(100.0, len(TRADED)).tolist(),
            rng.integers(*hours, len(TRADED)).tolist())


@dataclass(frozen=True)
class Fake:
    """One worthless idea; ``edge`` R per filled trade makes it a good one, for the power run."""

    seed: int
    often: float
    markets: tuple[str, ...]
    sizes: tuple[int, int]
    hours: tuple[int, int]
    minute: int | None  # None: any minute of ``hours``
    edge: float = 0.0
    link: bool = False

    @classmethod
    def draw(cls, seed: int, often: float, group: bool, edge: float = 0.0) -> "Fake":
        rng = np.random.default_rng([SEED, seed])
        names = list(GROUPS) if group else list(TRADED)
        pick = names[int(rng.integers(len(names)))]
        hours = WHOLE if rng.random() < 0.25 else DAY
        fixed = int(rng.integers(*hours)) if rng.random() < 0.5 else None
        return cls(seed, often, GROUPS[pick] if group else (pick,),
                   SIZES[int(rng.integers(len(SIZES)))], hours, fixed, edge)

    @property
    def params(self) -> dict[str, int]:
        # A day's strength is exponential, so a threshold of -100 ln(often) lets ``often`` through.
        return {"stop": self.sizes[0], "target": self.sizes[1],
                "threshold": max(round(-100 * float(np.log(self.often))), 10)}

    def rule(self, day: Day, params: dict[str, int]) -> list[Trade]:
        side, strength, minutes = _coins(self.seed, day.date.toordinal(), self.hours)
        out = []
        for k, m in enumerate(TRADED):
            if m in day.markets and strength[k] >= params["threshold"]:
                stop = max(round(day.adr[m] * params["stop"] / 100), 1)
                target = max(round(day.adr[m] * params["target"] / 100), TWO_R * stop)
                at = minutes[k] if self.minute is None else self.minute
                out.append(Trade(at, side, stop, target, m))
        return out


def worthless(scorer: Scorer, got: Score, edge: float = 0.0) -> Score:
    """``got`` with every trade's result replaced by a fair coin's, plus ``edge`` per fill."""
    daily, gross = np.zeros_like(got.daily), np.zeros_like(got.gross)
    for (col, trade, fill), fair in zip(got.fills, _fair(scorer, got, edge), strict=True):
        k = got.markets.index(trade.market)
        daily[k, col] += fair
        gross[k, col] += fair + gross_r(trade, fill) - net_r(trade, fill)
    return replace(got, daily=daily, gross=gross)


def _fair(scorer: Scorer, got: Score, edge: float) -> list[float]:
    """Each trade's worthless result: half the difference between its side and the other."""
    row = {d: i for i, d in enumerate(scorer.panel.days)}
    out = []
    for col, trade, fill in got.fills:
        other = replace(trade, side=-trade.side)
        mine = gross_r(trade, fill)
        fair = (mine - gross_r(other, scorer.replay(row[got.days[col]], other))) / 2
        out.append(fair + (edge if fill.entry_minute is not None else 0.0))
    return out


def attacks(scorer: Scorer, got: Score, edge: float = 0.0) -> Attacks:
    """The screen's attacks on a worthless idea. The other side of a worthless trade is its result
    turned over, edge included: an edge in its side is what the coin takes away."""

    def attacked(on: np.ndarray) -> Attacked:
        same = np.array([x for (col, _, _), x in zip(got.fills, _fair(scorer, got, edge),
                                                     strict=True) if on[col]])
        return Attacked(coin_runs(same, -same), {
            k: float(worthless(scorer, delayed(scorer, got, k, on), edge).total()[on].sum())
            for k in (DELAY, *SHOWN)})

    return attacked


class Worthless(Protocol):
    """What ``run`` needs of an idea: ``Fake`` here, ``Scrambled`` in ``scrambled``."""

    @property
    def seed(self) -> int: ...
    @property
    def often(self) -> float: ...
    @property
    def markets(self) -> tuple[str, ...]: ...
    @property
    def edge(self) -> float: ...
    @property
    def link(self) -> bool: ...
    @property
    def params(self) -> dict[str, int]: ...
    def rule(self, day: Day, params: dict[str, int]) -> list[Trade]: ...


def run(scorer: Scorer, fake: Worthless, menu: Sequence[str] = NAMES) -> dict[str, Any]:
    """One fake idea through steps 4 to 6, screened after every number of refinement rounds."""

    def score(rule: Rule, params: dict[str, int]) -> Score:
        return worthless(scorer, scorer.score(rule, params, fake.markets, *TRAINING), fake.edge)

    def screened(fixes: list[str], got: Score) -> dict[str, Any]:
        regime = next((f[5:] for f in fixes if f in ("only_calm", "only_wild")), None)
        rule = refine(fake.rule, fixes, SIGNAL)
        # A link passes a bar of minus infinity here: the bar is chosen later, from ``late_t``.
        result = screen(got, lambda: [score(rule, p) for p in nearby(fake.params)],
                        attacks(scorer, got, fake.edge), regime,
                        link_bar=float("-inf") if fake.link else None)
        out = {"t": round(result["t"], 3), "passed": result["passed"],
               "failed": [k for k, ok in result["checks"].items() if not ok]}
        return out | ({"late_t": round(result["late_t"], 3)} if "late_t" in result else {})

    now = score(fake.rule, fake.params)
    first = first_test(now)
    out: dict[str, Any] = {"seed": fake.seed, "often": fake.often, "group": len(fake.markets) > 1,
                           "edge": fake.edge, "first_test": first["passed"], "fixes": [],
                           "screens": []}
    if not first["passed"]:
        return out
    kept: list[str] = []
    refused: set[str] = set()
    out["screens"].append(screened(kept, now))
    for _ in range(ROUNDS):
        options = {f: score(refine(fake.rule, [*kept, f], SIGNAL), fake.params)
                   for f in menu if f not in kept and f not in refused}
        tried = {f: judge_fix(now, s, fake.link) for f, s in options.items()}
        good = [f for f, r in tried.items() if r.early]
        if good:
            best = max(good, key=lambda f: tried[f].early_t)
            out["fixes"].append([best, tried[best].kept])
            if tried[best].kept:
                kept, now = [*kept, best], options[best]
            else:
                refused.add(best)
        out["screens"].append(screened(kept, now))
    if out["screens"][-1]["passed"] and isinstance(fake, Fake):
        out["exam"] = _exam(scorer, fake, kept)
    return out


def _exam(scorer: Scorer, fake: Fake, kept: list[str]) -> bool:
    """The exam imitated: the idea's own days with fresh coins stand in for the sealed ones."""
    rule = refine(fake.rule, kept, SIGNAL)
    got = scorer.score(rule, fake.params, fake.markets, *RESEARCH)
    daily = worthless(scorer, got, fake.edge).total()
    fair = worthless(scorer, got).total()
    extra = daily - fair  # the edge stays, the luck is drawn again
    rng = np.random.default_rng([SEED, fake.seed, 1])
    days = rng.integers(0, len(daily), SEALED_SESSIONS)
    sealed = fair[days] * rng.choice([-1, 1], SEALED_SESSIONS) + extra[days]
    return bool(exam((len(daily), float(daily.sum()), float((daily**2).sum())), sealed)["passed"])


def cells(ideas: int, power: int) -> list[Fake]:
    """Every idea of the preregistered run: the worthless cells, then the power cells."""
    if max(ideas, power) > PER_CELL:
        raise ValueError(f"at most {PER_CELL} ideas a cell: their seeds would repeat")
    out, cell = [], 0
    for edge, n in ((0.0, ideas), (0.05, power), (0.10, power), (0.15, power)):
        for often in OFTEN:
            for group in (False, True):
                out += [Fake.draw(cell * PER_CELL + i, often, group, edge) for i in range(n)]
                cell += 1
    return out


_scorer: Scorer | None = None


def _open(panel: Path) -> None:
    global _scorer
    _scorer = Scorer(Panel.load(panel))


def _work(fake: Fake) -> dict[str, Any]:
    assert _scorer is not None
    return run(_scorer, fake)


def run_all(panel: Path, out: Path, fakes: Sequence[Any], jobs: int,
            work: Callable[[Any], dict[str, Any]] = _work,
            start: Callable[[Path], None] = _open) -> list[dict[str, Any]]:
    """Run ``fakes`` in ``jobs`` processes, one line per idea in ``out``; a rerun goes on there."""
    text = out.read_bytes() if out.exists() else b""
    whole = text[: text.rfind(b"\n") + 1]
    if whole != text:  # a kill cut the last line short
        os.truncate(out, len(whole))
    wanted = {f.seed for f in fakes}  # a file may hold another run's ideas too
    rows = list({r["seed"]: r for r in map(json.loads, whole.splitlines())
                 if r["seed"] in wanted}.values())
    done = {r["seed"] for r in rows}
    todo = [f for f in fakes if f.seed not in done]
    with ProcessPoolExecutor(jobs, initializer=start, initargs=(panel,)) as pool, \
            out.open("a") as fh:
        try:
            for row in pool.map(work, todo):
                fh.write(json.dumps(row) + "\n")
                fh.flush()
                rows.append(row)
        except BaseException:
            pool.shutdown(cancel_futures=True)  # or every idea still queued would run first
            raise
    return rows


def upper95(passed: int, n: int) -> float:
    """One-sided 95% Clopper-Pearson upper bound on a pass rate."""
    from scipy.stats import beta

    return 1.0 if passed == n else float(beta.ppf(0.95, passed + 1, n - passed))


def table(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pass rates per cell, by the number of refinement rounds allowed."""
    out = []
    for key in sorted({(r["edge"], r["often"], r["group"]) for r in rows}):
        cell = [r for r in rows if (r["edge"], r["often"], r["group"]) == key]
        n = len(cell)
        passes = [sum(r["first_test"] and r["screens"][k]["passed"] for r in cell)
                  for k in range(ROUNDS + 1)]
        out.append({"edge": key[0], "often": key[1], "group": key[2], "ideas": n,
                    "first_test": round(sum(r["first_test"] for r in cell) / n, 4),
                    "fix_kept": sum(ok for r in cell for _, ok in r["fixes"]),
                    "fix_offered": sum(len(r["fixes"]) for r in cell),
                    "screen": [round(p / n, 4) for p in passes],
                    "screen_upper95": [round(upper95(p, n), 4) for p in passes],
                    "exam": round(sum(bool(r.get("exam")) for r in cell) / n, 4)})
    return out
