"""Worthless ideas through the real funnel: how often does luck pass the screen?

Protocol: ``docs/research/2026-12-16-funnel-fake-ideas-preregistration.md``. A fake idea trades the
real research panel with a coin for its side. Each trade's result is replaced by half the
difference between its side and the other side, before costs, so its expected profit is exactly
zero after costs whatever fix is applied. Its refiner always takes the best-looking fix.

A fake idea enters with a limit, as in the preregistered run, or with a market or stop entry
(``entry``; [result](../../docs/research/2026-12-18-funnel-entry-fakes.md)). A stop entry's level is
``beyond`` percent of the average range past the decision close, a setting like any other. Each
entry type has its own block of seeds; the limit block is the preregistered run's.
"""

import json
import os
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from functools import lru_cache, partial
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from algua.funnel.engine import ENTRIES, Trade, gross_r, net_r
from algua.funnel.fixes import NAMES, refine
from algua.funnel.panel import Panel, index
from algua.funnel.score import Day, Rule, Score, Scorer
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
SIZES = ((25, 25), (25, 50), (15, 60))  # stop and target, percent of the average range
DAY, WHOLE = (index(8, 30), index(14)), (0, index(14))
SIGNAL = ("threshold", 1)
ROUNDS = 3
PER_CELL = 100_000  # seeds set aside for each cell
CELLS = 24  # cells of one entry type: four edges, three frequencies, one market or a group
BEYOND = 10  # a stop entry's level past the decision close, percent of the average range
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
    entry: str = "limit"

    @classmethod
    def draw(cls, seed: int, often: float, group: bool, edge: float = 0.0,
             entry: str = "limit") -> "Fake":
        rng = np.random.default_rng([SEED, seed])
        names = list(GROUPS) if group else list(TRADED)
        pick = names[int(rng.integers(len(names)))]
        hours = WHOLE if rng.random() < 0.25 else DAY
        fixed = int(rng.integers(*hours)) if rng.random() < 0.5 else None
        return cls(seed, often, GROUPS[pick] if group else (pick,),
                   SIZES[int(rng.integers(len(SIZES)))], hours, fixed, edge, entry=entry)

    @property
    def params(self) -> dict[str, int]:
        # A day's strength is exponential, so a threshold of -100 ln(often) lets ``often`` through.
        out = {"stop": self.sizes[0], "target": self.sizes[1],
               "threshold": max(round(-100 * float(np.log(self.often))), 10)}
        return out | ({"beyond": BEYOND} if self.entry == "stop" else {})

    def rule(self, day: Day, params: dict[str, int]) -> list[Trade]:
        side, strength, minutes = _coins(self.seed, day.date.toordinal(), self.hours)
        out = []
        for k, m in enumerate(TRADED):
            if m in day.markets and strength[k] >= params["threshold"]:
                stop, target = (max(round(day.adr[m] * params[x] / 100), 1)
                                for x in ("stop", "target"))
                at = minutes[k] if self.minute is None else self.minute
                offset = (max(round(day.adr[m] * params["beyond"] / 100), 1)
                          if self.entry == "stop" else None)
                out.append(Trade(at, side, stop, target, m, entry=self.entry, offset=offset))
        return out


def worthless(scorer: Scorer, got: Score, edge: float = 0.0) -> Score:
    """``got`` with every trade's result replaced by a fair coin's, plus ``edge`` per fill."""
    daily, gross = np.zeros_like(got.daily), np.zeros_like(got.gross)
    row = {d: i for i, d in enumerate(scorer.panel.days)}
    for col, trade, fill in got.fills:
        other = replace(trade, side=-trade.side)
        mine = gross_r(trade, fill)
        fair = (mine - gross_r(other, scorer.replay(row[got.days[col]], other))) / 2
        if fill.entry_minute is not None:
            fair += edge
        k = got.markets.index(trade.market)
        daily[k, col] += fair
        gross[k, col] += fair + mine - net_r(trade, fill)
    return replace(got, daily=daily, gross=gross)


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


def run(scorer: Scorer, fake: Worthless, menu: Sequence[str] = NAMES,
        rounds: int | None = None) -> dict[str, Any]:
    """One fake idea through steps 4 to 6, screened after every number of refinement rounds up to
    ``rounds`` (``ROUNDS`` when None)."""

    def score(rule: Rule, params: dict[str, int]) -> Score:
        return worthless(scorer, scorer.score(rule, params, fake.markets, *TRAINING), fake.edge)

    def screened(fixes: list[str], got: Score) -> dict[str, Any]:
        regime = next((f[5:] for f in fixes if f in ("only_calm", "only_wild")), None)
        rule = refine(fake.rule, fixes, SIGNAL)
        # A link passes a bar of minus infinity here: the bar is chosen later, from ``late_t``.
        result = screen(got, lambda: [score(rule, p) for p in nearby(fake.params)], regime,
                        link_bar=float("-inf") if fake.link else None)
        out = {"t": round(result["t"], 3), "passed": result["passed"],
               "failed": [k for k, ok in result["checks"].items() if not ok]}
        return out | ({"late_t": round(result["late_t"], 3)} if "late_t" in result else {})

    now = score(fake.rule, fake.params)
    first = first_test(now)
    out: dict[str, Any] = {"seed": fake.seed, "often": fake.often, "group": len(fake.markets) > 1,
                           "edge": fake.edge, "entry": getattr(fake, "entry", "limit"),
                           "rounds": ROUNDS if rounds is None else rounds,
                           "first_test": first["passed"], "fixes": [], "screens": []}
    if not first["passed"]:
        return out
    kept: list[str] = []
    refused: set[str] = set()
    out["screens"].append(screened(kept, now))
    for _ in range(ROUNDS if rounds is None else rounds):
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


def cells(ideas: int, power: int, entry: str = "limit") -> list[Fake]:
    """Every idea of the preregistered run: the worthless cells, then the power cells. Another
    entry type draws the same kinds of idea from its own block of seeds."""
    if max(ideas, power) > PER_CELL:
        raise ValueError(f"at most {PER_CELL} ideas a cell: their seeds would repeat")
    out, cell = [], ENTRIES.index(entry) * CELLS
    for edge, n in ((0.0, ideas), (0.05, power), (0.10, power), (0.15, power)):
        for often in OFTEN:
            for group in (False, True):
                out += [Fake.draw(cell * PER_CELL + i, often, group, edge, entry)
                        for i in range(n)]
                cell += 1
    return out


_scorer: Scorer | None = None


def _open(panel: Path) -> None:
    global _scorer
    _scorer = Scorer(Panel.load(panel))


def _work(fake: Fake, rounds: int | None = None) -> dict[str, Any]:
    assert _scorer is not None
    return run(_scorer, fake, rounds=rounds)


def worker(rounds: int) -> Callable[[Fake], dict[str, Any]]:
    """``_work`` with ``rounds`` refinement rounds, for ``run_all``."""
    return _work if rounds == ROUNDS else partial(_work, rounds=rounds)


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

    def key(r: dict[str, Any]) -> tuple[str, float, float, bool]:
        return r.get("entry", "limit"), r["edge"], r["often"], r["group"]

    for k in sorted({key(r) for r in rows}):
        cell = [r for r in rows if key(r) == k]
        n = len(cell)
        # Rows of earlier runs hold no ``rounds``; they all had ROUNDS.
        depths = {len(r["screens"]) for r in cell if r["first_test"]}
        if len(depths) > 1:
            raise ValueError(f"cell {k} mixes runs with different numbers of rounds")
        depth = depths.pop() if depths else 1 + max(r.get("rounds", ROUNDS) for r in cell)
        passes = [sum(r["first_test"] and r["screens"][j]["passed"] for r in cell)
                  for j in range(depth)]
        out.append({"entry": k[0], "edge": k[1], "often": k[2], "group": k[3], "ideas": n,
                    "first_test": round(sum(r["first_test"] for r in cell) / n, 4),
                    "fix_kept": sum(ok for r in cell for _, ok in r["fixes"]),
                    "fix_offered": sum(len(r["fixes"]) for r in cell),
                    "screen": [round(p / n, 4) for p in passes],
                    "screen_upper95": [round(upper95(p, n), 4) for p in passes],
                    "exam": round(sum(bool(r.get("exam")) for r in cell) / n, 4)})
    return out
