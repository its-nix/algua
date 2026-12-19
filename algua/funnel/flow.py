"""One idea through steps 4 to 7, each step once and in order, with everything in the ledger.

An idea file holds ``rule(day, params)``, ``PARAMS`` (whole numbers), ``MARKETS``, and may hold
``SIGNAL`` (the parameter that sets how strong a signal must be, and +1 or -1 for the stronger way)
and ``REGIME`` ("calm" or "wild"). What a step returns is what the refiner may see: numbers from
the early years, and for the late years only whether a fix helped.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from functools import partial
from math import isfinite
from pathlib import Path
from typing import Any

from algua.funnel import exam, steps
from algua.funnel.attacks import attack
from algua.funnel.engine import desk_ready, entries_in_code
from algua.funnel.fixes import FIRST, MENU, NAMES, SIGNALS, refine
from algua.funnel.ledger import Attempt, Ledger, Refused
from algua.funnel.panel import synthetic
from algua.funnel.score import IdeaFault, Rule, Score, Scorer, UnderTwoR
from algua.markets.specs import TRADED

# Engine, fixes, steps and what a rule sees; a change that moves results needs a new one. funnel-2
# (2026-12-18) gives rules ``Day.events`` and ``Day.month_end``: a funnel-1 rule scores the same.
# funnel-3 (2026-12-19) enforces the owner's 2R rule: a trade under 2R stops the idea, and the
# screen needs an average win at least twice the average loss. funnel-4 (2026-12-19) adds four
# kill-only screen checks: a coin for each trade's side, a decision a minute later, double costs,
# and an average cost per trade of at most 0.1R (``funnel.attacks``, ``steps.screen``). funnel-5
# (2026-12-19, owner): an idea that loses in the year after training never reaches the exam.
# funnel-6 (2026-12-19): market and stop entries (funnel-engine-2); a limit one plays as before.
VERSION = "funnel-6"
KEPT_BACK = ("research", "validation_r", "error", "entries")  # in the ledger, never in an answer
MAX_FIXES = 0  # set by the fake-idea run: with even one, over 2% of worthless ideas can pass
# Share of worthless ideas that pass the screen in that run's worst cell, for 0 to 3 fixes: as seen,
# and its 95% upper bound (docs/research/2026-12-16-funnel-fake-ideas-result.md).
LUCK = ((0.004, 0.0091), (0.019, 0.0278), (0.029, 0.0393), (0.037, 0.0484))
# The same for link ideas, and the t they need on 2019 to 2023 alone (the links result).
LINK_LUCK = ((0.012, 0.0194), (0.012, 0.0194), (0.012, 0.0194), (0.01, 0.0169))
LINK_BARS = (1.85, 2.25, 2.25, 2.2)
INVENTED = 320  # sessions of invented prices for ``check``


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
            raise Refused(f"{name}: has not passed the first test")
        if done[-1].step == "screen":
            raise Refused(f"{name}: already screened; a changed idea needs a new name")
        tried = [a for a in done if a.step == "fix"]
        return self._idea(name), [a.fixes[-1] for a in tried if a.result["kept"]], tried

    def test(self, name: str, source: str, link: bool = False) -> dict[str, Any]:
        """Step 4. Freezes the code, whatever the outcome. Asked again, it gives the same answer.
        ``link``: the idea came from the link search, which saw these same years."""
        try:
            idea = Idea.load(name, source)
        except MemoryError:  # the machine's fault
            raise
        except (Exception, SystemExit) as exc:
            raise Refused(f"{name}: {exc}") from exc
        self.ledger.freeze(name, source)
        if done := self.ledger.attempts(name, ("test",)):
            return done[0].result
        try:
            result = _plain(steps.first_test(self._score(idea, [])))
        except IdeaFault:
            result = {"passed": False, "error": self._fault(idea)}
        if link:
            result["link"] = True
        self._add(idea, "test", [], result)
        return result

    def _link(self, name: str) -> bool:
        return bool(self.ledger.attempts(name, ("test",))[0].result.get("link"))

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
            raise Refused(f"{name}: all {MAX_FIXES} tries are used")
        if fix in {a.fixes[-1] for a in tried}:
            raise Refused(f"{name}: {fix} was tried")
        if fix not in NAMES or (fix in SIGNALS and idea.signal is None):
            raise Refused(f"{name}: {fix} is not on its menu")
        link = self._link(name)
        try:
            got = steps.judge_fix(self._score(idea, kept), self._score(idea, [*kept, fix]), link)
            seen = _plain({"kept": got.kept, "early_t": got.early_t, "helps_early": got.early,
                           "helps_late": got.late if got.early and not link else None})
        except IdeaFault as exc:
            seen = {"kept": False, "early_t": None, "helps_early": False, "helps_late": None,
                    "error": str(exc)[:300]}
        self._add(idea, "fix", [*kept, fix], seen)
        seen.pop("error", None)  # its text could tell of the late years
        return seen | {"tries_left": MAX_FIXES - len(tried) - 1}

    def screen(self, name: str) -> dict[str, Any]:
        """Step 6, once: it ends refinement. Also keeps the evidence the exam will need. Asked
        again, it gives the same answer."""
        if done := self.ledger.attempts(name, ("screen",)):
            return {k: v for k, v in done[0].result.items() if k not in KEPT_BACK}
        idea, kept, _ = self._refinable(name)
        regime = next((f[5:] for f in kept if f in ("only_calm", "only_wild")), idea.regime)

        near: list[Attempt] = []

        def around() -> list[Score]:
            out = []
            for params in steps.nearby(idea.params):
                try:  # a nearby setting under 2R is not one the idea may trade: it is left out
                    out.append(self._score(idea, kept, params))
                except UnderTwoR:
                    near.append(Attempt(idea.id, "nearby", tuple(kept), params, {"under_2r": True}))
                    continue
                near.append(Attempt(idea.id, "nearby", tuple(kept), params,
                                    {"net_r": float(out[-1].total().sum())}))
            return out

        bar = LINK_BARS[MAX_FIXES] if self._link(name) else None
        kept_back: dict[str, Any] = {}  # in the ledger, not in the answer
        try:
            got = self._score(idea, kept)
            result = _plain(steps.screen(got, around, partial(attack, self.scorer, got), regime,
                                         link_bar=bar))
        except IdeaFault as exc:
            result = {"passed": False, "t": None, "checks": {"runs": False}}
            kept_back["error"] = str(exc)[:300]
            kept_back["entries"] = sorted(entries_in_code(idea.source) | {"unknown"})
        else:
            kept_back["research"], kept_back["validation_r"], entries = self._research(idea, kept)
            kept_back["entries"] = sorted(entries | {t.entry for _, t, _ in got.fills}
                                          | entries_in_code(idea.source))
        self._add(idea, "screen", kept, result | kept_back, near)
        return result

    def _research(self, idea: Idea, fixes: Sequence[str]
                  ) -> tuple[list[float] | None, float | None, set[str]]:
        """The exam's evidence, net R of the year after training (which never decides the screen;
        since funnel-5 an idea losing in it never reaches the exam) and the entries used."""
        try:
            got = self._score(idea, fixes, window=steps.RESEARCH)
        except IdeaFault:
            return None, None, set()
        daily = got.total()
        later = float(daily[steps.inside(got, steps.VALIDATION)].sum())
        return ([len(daily), float(daily.sum()), float((daily**2).sum())], later,
                {t.entry for _, t, _ in got.fills})

    def submit(self, name: str, inbox: Path) -> dict[str, Any]:
        """Step 7: the refined idea to the judge's mailbox, with its evidence from the ledger."""
        done = self.ledger.attempts(name, ("screen",))
        if not done or not done[0].result["passed"]:
            raise Refused(f"{name}: has not passed the screen")
        idea, last = self._idea(name), done[0]
        if last.result["research"] is None:
            raise Refused(f"{name}: no evidence for the exam, its rule breaks after the "
                             "training years; a repaired idea needs a new name")
        if not last.result.get("validation_r", 0.0) > 0:  # owner decision, 2026-12-19
            raise Refused(f"{name}: did not make money in the year after training, so it never "
                          "reaches the exam")
        return exam.submit(inbox, name, idea.refined_source(last.fixes), {
            "params": idea.params, "markets": list(idea.markets),
            "research": last.result["research"]}, desk_ready=desk_ready(last.result))


def check(name: str, source: str) -> dict[str, Any]:
    """An idea's code on invented prices: does it run, trade, and keep from peeking? No trial."""
    try:
        idea = Idea.load(name, source)
        got = Scorer(synthetic(INVENTED)).score(idea.rule, idea.params, idea.markets,
                                                date.min, date.max)
    except MemoryError:  # the machine's fault
        raise
    except (Exception, SystemExit) as exc:  # noqa: BLE001 - the writer gets the reason back
        cause = f": {exc.__cause__}" if exc.__cause__ else ""  # on invented prices it may speak
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}{cause}"[:600]}
    return {"ok": True, "markets": list(idea.markets), "signals": len(got.fills),
            "sessions": len(got.days)}


def _plain(result: dict[str, Any]) -> dict[str, Any]:
    """Strict JSON has no infinity: a t that does not exist is null."""
    return {k: None if isinstance(v, float) and not isfinite(v) else v for k, v in result.items()}


def _shape(result: dict[str, Any], step: str) -> dict[str, Any]:
    """The reporting fields of ``funnel.shape``; results before funnel-2 have none."""
    return {f"{step}_{k}": result[k] for k in ("per_trade", "path") if k in result}


def report(ledger: Ledger) -> dict[str, Any]:
    """How far every idea came."""
    done = ledger.attempts()
    ideas: dict[str, dict[str, Any]] = {}
    luck = [0.0, 0.0]
    for a in done:
        idea = ideas.setdefault(a.idea, {"first_test": None, "fixes": [], "screen": None})
        if a.step == "test":
            idea["first_test"] = a.result["passed"]
            idea |= _shape(a.result, "test")
            shares = (LINK_LUCK if a.result.get("link") else LUCK)[MAX_FIXES]
            luck = [x + share for x, share in zip(luck, shares, strict=True)]
        elif a.step == "fix" and a.result["kept"]:
            idea["fixes"].append(a.fixes[-1])
        elif a.step == "screen":
            t = a.result["t"]
            idea |= {"screen": a.result["passed"], "t": None if t is None else round(t, 2),
                     "failed": [k for k, ok in a.result["checks"].items() if not ok],
                     "desk_ready": desk_ready(a.result),
                     "validation_year_profit": None if a.result.get("validation_r") is None
                     else a.result["validation_r"] > 0,
                     **_shape(a.result, "screen")}
    return {"ideas": len(ideas), "passed_first_test": sum(bool(i["first_test"]) for i in
                                                          ideas.values()),
            "passed_screen": sum(bool(i["screen"]) for i in ideas.values()),
            "passed_validation_year": sum(bool(i["screen"]) and i["validation_year_profit"] is True
                                          for i in ideas.values() if "validation_year_profit" in i),
            "passes_by_luck_if_all_worthless": {"seen": round(luck[0], 2),
                                                "at_most": round(luck[1], 2)},
            "settings_scored": sum(a.step != "screen" for a in done), "by_idea": ideas}
