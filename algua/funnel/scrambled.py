"""Links of scrambled data through the real funnel: how strict must the late years be?

Protocol: ``docs/research/2026-12-16-funnel-links-preregistration.md``. Each idea trades a strong
link of a scrambled search, so the early years look good and the late years owe it nothing.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from algua.funnel.engine import Trade
from algua.funnel.fakes import OFTEN, ROUNDS, SEED, SIZES, run, run_all, upper95
from algua.funnel.links import MOMENTS, SHOWN, Measured, measure, shifts, strengths, strongest
from algua.funnel.panel import Panel
from algua.funnel.score import TWO_R, Day, Scorer

MOST = 0.02  # the share of worthless ideas that may pass
SCRAMBLES = 100


@dataclass(frozen=True, eq=False)
class Scrambled:
    """A link of the scrambled search, traded its early-years way round."""

    seed: int
    often: float
    markets: tuple[str, ...]
    sizes: tuple[int, int]
    minute: int
    way: int
    cut: int  # thousandths: how far from usual the fact must be
    value: dict[date, float]  # the fact on each session, less its usual
    edge: float = 0.0
    link: bool = True

    @classmethod
    def draw(cls, scorer: Scorer, got: Measured, shift: int, pick: int, seed: int, often: float
             ) -> "Scrambled":
        link = strongest(strengths(got, shift))[pick]
        value = np.roll(got.known[link.fact, link.moment], shift)
        early = value[got.early & ~np.isnan(value)]
        value = value - (float(np.median(early)) if got.facts[link.fact].ratio else 0.0)
        sizes = np.abs(value[got.early & (np.nan_to_num(value) != 0)])
        cut = max(round(1000 * float(np.quantile(sizes, 1 - often))), 1)
        rng = np.random.default_rng([SEED, seed])
        return cls(seed, often, (link.market,), SIZES[int(rng.integers(len(SIZES)))],
                   list(MOMENTS.values())[link.moment], 1 if link.t > 0 else -1, cut,
                   {d: float(v) for d, v in zip(scorer.panel.days, value, strict=True) if v == v})

    @property
    def params(self) -> dict[str, int]:
        return {"stop": self.sizes[0], "target": self.sizes[1], "threshold": self.cut}

    def rule(self, day: Day, params: dict[str, int]) -> list[Trade]:
        v = self.value.get(day.date, 0.0)
        if v == 0 or round(abs(v) * 1000) < params["threshold"]:
            return []
        side = self.way if v > 0 else -self.way
        out = []
        for m in day.markets:
            stop = max(round(day.adr[m] * params["stop"] / 100), 1)
            target = max(round(day.adr[m] * params["target"] / 100), TWO_R * stop)
            out.append(Trade(self.minute, side, stop, target, m))
        return out


@dataclass(frozen=True)
class LinkDraw:
    """Which scrambled link to trade; each process finds it in its own copy of the search."""

    seed: int
    scramble: int
    pick: int
    often: float


def link_draws(scrambles: int = SCRAMBLES, each: int = 10) -> list[LinkDraw]:
    out = []
    for cell, often in enumerate(OFTEN):
        for s in range(scrambles):
            picks = np.random.default_rng([SEED, s, 5]).choice(SHOWN, each, replace=False)
            out += [LinkDraw((100 + cell) * 100_000 + s * each + n, s, int(p), often)
                    for n, p in enumerate(picks)]
    return out


_open: tuple[Scorer, Measured, list[int]] | None = None


def _start(panel: Path) -> None:
    global _open
    scorer = Scorer(Panel.load(panel))
    got = measure(scorer)
    _open = scorer, got, shifts(got, SCRAMBLES, SEED)


def _work(x: LinkDraw) -> dict[str, Any]:
    assert _open is not None
    scorer, got, moved = _open
    return run(scorer, Scrambled.draw(scorer, got, moved[x.scramble], x.pick, x.seed, x.often))


def run_links(panel: Path, out: Path, draws: Sequence[LinkDraw], jobs: int
              ) -> list[dict[str, Any]]:
    return run_all(panel, out, draws, jobs, _work, _start)


def link_bar(rows: Sequence[dict[str, Any]], rounds: int = ROUNDS) -> dict[str, Any]:
    """The preregistered rule: the lowest bar from 1.00 that keeps luck at 2% at every frequency."""
    cells = {o: [r for r in rows if r["often"] == o] for o in OFTEN}
    late = {o: sorted((r["screens"][rounds]["late_t"] for r in c if r["first_test"]
                       and r["screens"][rounds]["passed"]), reverse=True)
            for o, c in cells.items()}

    def worst(bar: float) -> float:
        return max(upper95(sum(t >= bar for t in late[o]), len(c)) for o, c in cells.items())

    bar = next((b / 100 for b in range(100, 1000, 5) if worst(b / 100) <= MOST), None)
    return {"bar": bar, "by_often": {str(o): {
        "ideas": len(c), "first_test": sum(r["first_test"] for r in c), "pass_without_bar":
        len(late[o]), "pass_at_bar": sum(t >= bar for t in late[o]) if bar else None}
        for o, c in cells.items()}}
