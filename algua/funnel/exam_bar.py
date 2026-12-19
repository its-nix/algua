"""The sealed-only exam's bar, set from fake ideas and never from sealed data.

Protocol: ``docs/research/2026-12-18-exam-sealed-only-preregistration.md``. Worthless and
planted-edge ideas (``fakes.Fake``) go through the first test and the screen at zero fixes, as
real ideas do today. An idea that reaches the exam sits it ``DRAWS`` times in imitation: each time
500 of its own research sessions are drawn again with fresh coins for the side, and the planted
edge, if any, stays. Every rule in ``RULES`` marks every draw, so the old rule and each candidate
bar see the same sessions.
"""

import json
from collections.abc import Sequence
from pathlib import Path
from statistics import median
from typing import Any

import numpy as np

from algua.funnel.fakes import (
    OFTEN,
    PER_CELL,
    SEALED_SESSIONS,
    SEED,
    Fake,
    attacks,
    run_all,
    worthless,
)
from algua.funnel.panel import Panel
from algua.funnel.score import Score, Scorer
from algua.funnel.steps import RESEARCH, TRAINING, first_test, inside, nearby, screen
from algua.scoring.exam import MIN_DAYS, POOLED, RULES, SEALED_BARS, sealed_rule

IDEAS, POWER = 1000, 100  # a worthless and a planted-edge cell (amendments 1 and 3)
DRAWS = 1000  # imitated exams per idea that reaches the exam
EDGES = (0.1, 0.2, 0.3)  # planted R per filled trade
PACE = (0.1, 0.2, 0.4)  # signal share for about 20, 50 and 100 filled trades a year (pilot)
POWER_CELL = 30  # power seeds start at cell 30: clear of ``fakes.cells`` (cells 0 to 23)
LUCK = 0.05  # the most a bar may let through of the worthless ideas that passed the screen
USEFUL = (0.2, 0.4, 0.5)  # a useful bar keeps half the screened +0.2 R ideas at about 100 a year
BOOT = 10_000


def cells(ideas: int, power: int) -> list[Fake]:
    """Worthless ideas, the same seeds as ``fakes.cells``; then one-market planted edges."""
    if max(ideas, power) > PER_CELL:
        raise ValueError(f"at most {PER_CELL} ideas a cell: their seeds would repeat")
    out, cell = [], 0
    for often in OFTEN:
        for group in (False, True):
            out += [Fake.draw(cell * PER_CELL + i, often, group) for i in range(ideas)]
            cell += 1
    cell = POWER_CELL
    for edge in EDGES:
        for often in PACE:
            out += [Fake.draw(cell * PER_CELL + i, often, False, edge) for i in range(power)]
            cell += 1
    return out


def screened_in(path: Path) -> set[int]:
    """Seeds of the worthless ideas that passed the screen at zero fixes in an earlier fake run."""
    rows = map(json.loads, path.read_text().splitlines())
    return {r["seed"] for r in rows if not r["edge"] and r["screens"] and r["screens"][0]["passed"]}


def agreement(rows: Sequence[dict[str, Any]], path: Path) -> dict[str, int]:
    """Rows of this run against the same ideas in an earlier fake run: first test and screen."""
    old = {r["seed"]: (r["first_test"], bool(r["screens"]) and r["screens"][0]["passed"])
           for r in map(json.loads, path.read_text().splitlines()) if not r["edge"]}
    both = [r for r in rows if r["seed"] in old]
    return {"compared": len(both),
            "differ": sum((r["first_test"], bool(r.get("screen"))) != old[r["seed"]]
                          for r in both)}


def _score(scorer: Scorer, fake: Fake, params: dict[str, int], window: tuple) -> Score:
    return worthless(scorer, scorer.score(fake.rule, params, fake.markets, *window), fake.edge)


def run(scorer: Scorer, fake: Fake) -> dict[str, Any]:
    """One idea at zero fixes. A worthless one sits the exam only if it passed the screen; a
    planted edge sits it once it passed the first test, so the exam's power is seen on its own."""
    now = _score(scorer, fake, fake.params, TRAINING)
    on = inside(now, TRAINING)
    first = first_test(now)
    out: dict[str, Any] = {"seed": fake.seed, "often": fake.often, "group": len(fake.markets) > 1,
                           "edge": fake.edge, "first_test": first["passed"],
                           "trades_a_year": round(float(now.trades[:, on].sum()) * 252
                                                  / int(on.sum()), 1)}
    if not first["passed"]:
        return out
    out["screen"] = screen(now, lambda: [_score(scorer, fake, p, TRAINING)
                                         for p in nearby(fake.params)],
                           attacks(scorer, now, fake.edge))["passed"]
    if out["screen"] or fake.edge:
        out["exam"] = imitate(scorer, fake)
    return out


def imitate(scorer: Scorer, fake: Fake, draws: int = DRAWS) -> dict[str, float]:
    """The share of ``draws`` imitated exams each rule passes, and the share inconclusive."""
    got = scorer.score(fake.rule, fake.params, fake.markets, *RESEARCH)
    fair = worthless(scorer, got).total()
    extra = np.zeros(len(fair))
    for col, _, fill in got.fills:
        if fill.entry_minute is not None:
            extra[col] += fake.edge
    daily, traded = fair + extra, got.trades.sum(axis=0) > 0
    research = (len(daily), float(daily.sum()), float((daily**2).sum()))
    rng = np.random.default_rng([SEED, fake.seed, 2])
    days = rng.integers(0, len(daily), (draws, SEALED_SESSIONS))
    sealed = fair[days] * rng.choice([-1, 1], (draws, SEALED_SESSIONS)) + extra[days]
    enough = traded[days].sum(axis=1) >= MIN_DAYS  # fewer: inconclusive, never a pass
    out = {"inconclusive": round(1 - float(enough.mean()), 4)}
    for name, rule in RULES.items():
        out[name] = round(sum(bool(ok and rule(research, s)["passed"])
                              for ok, s in zip(enough, sealed, strict=True)) / draws, 4)
    return out


def _mean_upper(shares: Sequence[float], seed: int) -> tuple[float, float] | None:
    """Mean share and its one-sided 95% upper bound, ideas resampled."""
    if not shares:
        return None
    x = np.asarray(shares)
    means = x[np.random.default_rng([SEED, seed]).integers(0, len(x), (BOOT, len(x)))].mean(1)
    return round(float(x.mean()), 4), round(float(np.quantile(means, 0.95)), 4)


def table(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Per cell: how many reached the exam, and each rule's pass share among them."""
    names = list(RULES)
    cells_out = []
    for key in sorted({(r["edge"], r["often"], r["group"]) for r in rows}):
        cell = [r for r in rows if (r["edge"], r["often"], r["group"]) == key]
        screened = [r for r in cell if r.get("screen")]
        entry: dict[str, Any] = {
            "edge": key[0], "often": key[1], "group": key[2], "ideas": len(cell),
            "trades_a_year": median(r["trades_a_year"] for r in cell),
            "first_test": sum(r["first_test"] for r in cell), "screen": len(screened),
            "given_screen": {n: _mean_upper([r["exam"][n] for r in screened], 1) for n in names}}
        if key[0]:
            sat = [r for r in cell if "exam" in r]
            entry["exam_alone"] = {n: round(float(np.mean([r["exam"][n] for r in sat])), 4)
                                   if sat else None for n in names}
            entry["funnel"] = {n: round(sum(r["exam"][n] for r in screened) / len(cell), 4)
                               for n in names}
        cells_out.append(entry)
    luck = [r for r in rows if not r["edge"] and r.get("screen")]
    worthless_cells = [r for r in rows if not r["edge"]]
    return {"cells": cells_out, "worthless": {
        "ideas": len(worthless_cells), "screen": len(luck),
        "given_screen": {n: _mean_upper([r["exam"][n] for r in luck], 2) for n in names}},
        "choice": choose(rows)}


def choose(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """The preregistered rule. The lowest candidate bar whose upper bound on luck after the screen
    is at most ``LUCK``; it is chosen only if it also keeps half of the screened +0.2 R ideas at
    about 100 trades a year. Otherwise there is no choice: the trade-off goes to the owner."""
    luck = [r["exam"] for r in rows if not r["edge"] and r.get("screen")]
    edge, often, need = USEFUL
    good = [r["exam"] for r in rows if r["edge"] == edge and r["often"] == often
            and r.get("screen")]
    if not luck or not good:
        return {"bar": None, "why": "no worthless or no planted-edge idea passed the screen"}
    assert list(SEALED_BARS) == sorted(SEALED_BARS)  # the lowest safe bar comes first
    for bar in SEALED_BARS:
        name = sealed_rule(bar)
        bound = _mean_upper([x[name] for x in luck], 2)
        assert bound is not None
        if bound[1] <= LUCK:
            power = round(float(np.mean([x[name] for x in good])), 4)
            if power >= need:
                return {"bar": bar, "rule": name, "luck_upper95": bound[1], "power": power}
            return {"bar": None, "lowest_safe": bar, "luck_upper95": bound[1], "power": power,
                    "why": "the lowest safe bar keeps under half of the useful edge: owner's call"}
    return {"bar": None, "why": f"no candidate keeps luck at {LUCK:.0%}: owner's call",
            "old_rule": POOLED}


_scorer: Scorer | None = None


def _open(panel: Path) -> None:
    global _scorer
    _scorer = Scorer(Panel.load(panel))


def _work(fake: Fake) -> dict[str, Any]:
    assert _scorer is not None
    return run(_scorer, fake)


def run_cells(panel: Path, out: Path, fakes: Sequence[Fake], jobs: int) -> list[dict[str, Any]]:
    return run_all(panel, out, fakes, jobs, _work, _open)


def main(panel: Path, out: Path, jobs: int, earlier: Path | None) -> dict[str, Any]:
    """``algua funnel exam-bar``. ``earlier``: a fake run whose worthless ideas that passed the
    screen are the only ones scored again (amendment 2); its agreement with this run is printed."""
    todo = cells(IDEAS, POWER)
    if earlier is not None:
        keep = screened_in(earlier)
        todo = [f for f in todo if f.edge or f.seed in keep]
    got = table(run_cells(panel, out, todo, jobs))
    if earlier is not None:
        rows = [json.loads(x) for x in out.read_text().splitlines()]
        got |= {"earlier_run": agreement(rows, earlier) | {"screened": len(keep)}}
    return got
