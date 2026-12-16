"""One idea through steps 4 to 7, each step once and in order, with everything in the ledger.

An idea file holds ``rule(day, params)``, ``PARAMS`` (whole numbers), ``MARKETS``, and may hold
``SIGNAL`` (the parameter that sets how strong a signal must be, and +1 or -1 for the stronger way)
and ``REGIME`` ("calm" or "wild"). What a step returns is what the refiner may see: numbers from
the early years, and for the late years only whether a fix helped.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any

from algua.funnel import exam, steps
from algua.funnel.fixes import FIRST, MENU, NAMES, refine
from algua.funnel.ledger import Attempt, Ledger
from algua.funnel.score import IdeaFault, Rule, Score, Scorer
from algua.markets.specs import TRADED

VERSION = "funnel-1"  # engine, fixes and steps; a change that moves results needs a new one
MAX_FIXES = 0  # set by the fake-idea run: with even one, over 2% of worthless ideas can pass
# Share of worthless ideas that pass the screen in that run's worst cell, for 0 to 3 fixes: as seen,
# and its 95% upper bound (docs/research/2026-12-16-funnel-fake-ideas-result.md).
LUCK = ((0.004, 0.0091), (0.019, 0.0278), (0.029, 0.0393), (0.037, 0.0484))


@dataclass(frozen=True)
class Idea:
    id: str
    source: str
    rule: Rule
    params: dict[str, int]
    markets: tuple[str, ...]
    signal: tuple[str, int] | None
    regime: str | None

    @classmethod
    def load(cls, name: str, source: str) -> "Idea":
        if not re.fullmatch(r"[a-z][a-z0-9_]{2,60}", name):
            raise ValueError("an idea's name is 3 to 61 of a-z, 0-9 and _, from a letter")
        module = exam.load_rule(source)
        if missing := [x for x in ("rule", "PARAMS", "MARKETS") if not hasattr(module, x)]:
            raise ValueError(f"an idea's file needs {', '.join(missing)}")
        params, markets = dict(module.PARAMS), tuple(module.MARKETS)
        signal, regime = getattr(module, "SIGNAL", None), getattr(module, "REGIME", None)
        if signal is not None and not isinstance(signal, tuple | list):
            raise ValueError("SIGNAL is one of PARAMS and +1 or -1")
        if not params or any(type(v) is not int or v <= 0 for v in params.values()):
            raise ValueError("PARAMS needs at least one setting, all whole numbers above zero")
        if not markets or not set(markets) <= set(TRADED) or len(set(markets)) < len(markets):
            raise ValueError(f"MARKETS must be among {list(TRADED)}, each once")
        if signal is not None and (len(signal) != 2 or signal[0] not in list(params)
                                   or signal[1] not in (1, -1)):
            raise ValueError("SIGNAL is one of PARAMS and +1 or -1")
        if regime not in (None, "calm", "wild"):
            raise ValueError('REGIME is "calm" or "wild"')
        return cls(name, source, module.rule, params, markets,
                   None if signal is None else (signal[0], signal[1]), regime)

    def refined_source(self, fixes: Sequence[str]) -> str:
        """One file that trades the refined idea: what the judge, and later the desk, runs."""
        if not fixes:
            return self.source
        return (f"{self.source.rstrip()}\n\n\nfrom algua.funnel.fixes import refine as _refine\n\n"
                f"rule = _refine(rule, {list(fixes)!r}, {self.signal!r})\n")


class Flow:
    def __init__(self, scorer: Scorer, ledger: Ledger) -> None:
        self.scorer, self.ledger = scorer, ledger

    def _idea(self, name: str) -> Idea:
        return Idea.load(name, self.ledger.source(name))

    def _score(self, idea: Idea, fixes: Sequence[str], params: dict[str, int] | None = None,
               window: steps.Window | None = None) -> Score:
        return self.scorer.score(refine(idea.rule, fixes, idea.signal), params or idea.params,
                                 idea.markets, *(window or steps.TRAINING))

    def _fault(self, idea: Idea) -> str:
        """Why its rule breaks, in words that tell nothing of the late years."""
        try:
            self._score(idea, [], window=steps.EARLY)
        except IdeaFault as exc:
            return str(exc)[:300]
        return "the rule breaks on some day after the early years"

    def _add(self, idea: Idea, step: str, fixes: Sequence[str], result: dict[str, Any],
             before: Sequence[Attempt] = ()) -> None:
        self.ledger.add([*before, Attempt(idea.id, step, tuple(fixes), idea.params, result)],
                        VERSION)

    def _refinable(self, name: str) -> tuple[Idea, list[str], list[Attempt]]:
        """A tested idea that has not been screened, its kept fixes and all it tried."""
        done = self.ledger.attempts(name, ("test", "fix", "screen"))
        if not done or not done[0].result["passed"]:
            raise ValueError(f"{name}: has not passed the first test")
        if done[-1].step == "screen":
            raise ValueError(f"{name}: already screened; a changed idea needs a new name")
        tried = [a for a in done if a.step == "fix"]
        return self._idea(name), [a.fixes[-1] for a in tried if a.result["kept"]], tried

    def test(self, name: str, source: str) -> dict[str, Any]:
        """Step 4. Freezes the code, whatever the outcome."""
        idea = Idea.load(name, source)
        self.ledger.freeze(name, source)
        if self.ledger.attempts(name, ("test",)):
            raise ValueError(f"{name}: already tested")
        try:
            result = _plain(steps.first_test(self._score(idea, [])))
        except IdeaFault:
            result = {"passed": False, "error": self._fault(idea)}
        self._add(idea, "test", [], result)
        return result

    def losses(self, name: str) -> dict[str, Any]:
        """Step 5's report on the early years, with the kept fixes on, and the fixes left to try."""
        idea, kept, tried = self._refinable(name)
        menu = [f for f in (NAMES if idea.signal else (*MENU, FIRST))
                if len(tried) < MAX_FIXES and f not in {a.fixes[-1] for a in tried}]
        return {"kept": kept, "tries_left": MAX_FIXES - len(tried), "menu": menu,
                "trades": steps.losses(self._score(idea, kept), self.scorer)}

    def fix(self, name: str, fix: str) -> dict[str, Any]:
        """Try one fix from the menu. A refused one uses up a try too."""
        idea, kept, tried = self._refinable(name)
        if len(tried) >= MAX_FIXES:
            raise ValueError(f"{name}: all {MAX_FIXES} tries are used")
        if fix in {a.fixes[-1] for a in tried}:
            raise ValueError(f"{name}: {fix} was tried")
        refine(idea.rule, [fix], idea.signal)  # refuses a fix that is unknown or does not fit
        try:
            got = steps.judge_fix(self._score(idea, kept), self._score(idea, [*kept, fix]))
            seen = _plain({"kept": got.kept, "early_t": got.early_t, "helps_early": got.early,
                           "helps_late": got.late if got.early else None})
        except IdeaFault as exc:
            seen = {"kept": False, "early_t": None, "helps_early": False, "helps_late": None,
                    "error": str(exc)[:300]}
        self._add(idea, "fix", [*kept, fix], seen)
        seen.pop("error", None)  # its text could tell of the late years
        return seen | {"tries_left": MAX_FIXES - len(tried) - 1}

    def screen(self, name: str) -> dict[str, Any]:
        """Step 6, once: it ends refinement. Also keeps the evidence the exam will need."""
        idea, kept, _ = self._refinable(name)
        regime = next((f[5:] for f in kept if f in ("only_calm", "only_wild")), idea.regime)

        near: list[Attempt] = []

        def around() -> list[Score]:
            out = []
            for params in steps.nearby(idea.params):
                out.append(self._score(idea, kept, params))
                near.append(Attempt(idea.id, "nearby", tuple(kept), params,
                                    {"net_r": float(out[-1].total().sum())}))
            return out

        kept_back: dict[str, Any] = {}  # in the ledger, not in the answer
        try:
            result = _plain(steps.screen(self._score(idea, kept), around, regime))
        except IdeaFault as exc:
            result = {"passed": False, "t": None, "checks": {"runs": False}}
            kept_back["error"] = str(exc)[:300]
        else:
            kept_back["research"] = self._research(idea, kept)
        self._add(idea, "screen", kept, result | kept_back, near)
        return result

    def _research(self, idea: Idea, fixes: Sequence[str]) -> list[float] | None:
        """The exam's evidence. It adds the year after training, which never decides the screen."""
        try:
            daily = self._score(idea, fixes, window=steps.RESEARCH).total()
        except IdeaFault:
            return None
        return [len(daily), float(daily.sum()), float((daily**2).sum())]

    def submit(self, name: str, inbox: Path) -> dict[str, Any]:
        """Step 7: the refined idea to the judge's mailbox, with its evidence from the ledger."""
        done = self.ledger.attempts(name, ("screen",))
        if not done or not done[0].result["passed"]:
            raise ValueError(f"{name}: has not passed the screen")
        idea, last = self._idea(name), done[0]
        if last.result["research"] is None:
            raise ValueError(f"{name}: no evidence for the exam, its rule breaks after the "
                             "training years; a repaired idea needs a new name")
        return exam.submit(inbox, name, idea.refined_source(last.fixes), {
            "params": idea.params, "markets": list(idea.markets),
            "research": last.result["research"]})


def _plain(result: dict[str, Any]) -> dict[str, Any]:
    """Strict JSON has no infinity: a t that does not exist is null."""
    return {k: None if isinstance(v, float) and not isfinite(v) else v for k, v in result.items()}


def report(ledger: Ledger) -> dict[str, Any]:
    """How far every idea came."""
    done = ledger.attempts()
    ideas: dict[str, dict[str, Any]] = {}
    for a in done:
        idea = ideas.setdefault(a.idea, {"first_test": None, "fixes": [], "screen": None})
        if a.step == "test":
            idea["first_test"] = a.result["passed"]
        elif a.step == "fix" and a.result["kept"]:
            idea["fixes"].append(a.fixes[-1])
        elif a.step == "screen":
            t = a.result["t"]
            idea |= {"screen": a.result["passed"], "t": None if t is None else round(t, 2),
                     "failed": [k for k, ok in a.result["checks"].items() if not ok]}
    return {"ideas": len(ideas), "passed_first_test": sum(bool(i["first_test"]) for i in
                                                          ideas.values()),
            "passed_screen": sum(bool(i["screen"]) for i in ideas.values()),
            "passes_by_luck_if_all_worthless": {
                k: round(share * len(ideas), 2)
                for k, share in zip(("seen", "at_most"), LUCK[MAX_FIXES], strict=True)},
            "settings_scored": sum(a.step != "screen" for a in done), "by_idea": ideas}
