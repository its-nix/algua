"""The final exam's arithmetic. Pure: the caller brings the sealed results (only the judge can).

Every verdict names the rule that gave it (rule 5). ``RULES`` holds each rule by name and is
only ever added to, so a past verdict can always be worked out again with its own rule.
"""

from collections.abc import Callable, Iterable
from typing import Any

import numpy as np

EXAM_T = 3.0
MIN_DAYS = 30  # fewer separate sealed days with a filled trade: inconclusive, under every rule
VERDICTS = ("pass", "fail", "inconclusive", "error")
POOLED = "pooled-t3"  # the judge's rule until 2026-12-18
SEALED_BARS = (1.65, 2.0, 2.33)  # the preregistered candidates (2026-12-18)
FORWARD_BARS = (1.65,)  # owner, 2026-12-19: the sealed bar, on a tagged idea's forward sessions
FORWARD_LUCK = 0.05  # how often a worthless idea passes t >= 1.65, one-sided

Research = tuple[int, float, float]
Rule = Callable[[Research, np.ndarray], dict[str, float | bool]]


def exam(research: Research, sealed: np.ndarray) -> dict[str, float | bool]:
    """The pooled rule: positive sealed R, and t >= 3 over research and sealed sessions together.

    ``research`` is (sessions, sum, sum of squares) of the kept setting's daily R. The research
    years carry most of the weight, so a lucky screen pass often passes this too: kept only to
    work out past verdicts again.
    """
    n, total, squares = research
    n, total = n + len(sealed), total + float(sealed.sum())
    squares += float((sealed**2).sum())
    variance = (squares - total**2 / n) / (n - 1)
    t = total / n / (variance / n) ** 0.5 if variance > 0 else float("-inf")
    return {"sealed_positive": bool(sealed.sum() > 0), "combined_t": t,
            "passed": bool(sealed.sum() > 0 and t >= EXAM_T)}


def sealed_t(sealed: np.ndarray) -> float:
    """t of the daily mean over the sealed sessions alone; minus infinity where nothing varies."""
    sd = float(sealed.std(ddof=1)) if len(sealed) > 1 else 0.0
    return float(sealed.mean()) / sd * len(sealed) ** 0.5 if sd > 0 else float("-inf")


def sealed_exam(sealed: np.ndarray, bar: float) -> dict[str, float | bool]:
    """The sealed years on their own: positive net R and a t of daily R of at least ``bar``.
    The research evidence decides nothing here: it already decided the screen."""
    t, net = sealed_t(sealed), float(sealed.sum())
    return {"sealed_positive": net > 0, "sealed_t": t, "passed": bool(net > 0 and t >= bar)}


def sealed_rule(bar: float) -> str:
    return f"sealed-t{bar:.2f}"


def forward_rule(bar: float) -> str:
    """The same arithmetic as ``sealed_rule``, on the sessions after an idea's code froze."""
    return f"forward-t{bar:.2f}"


def _at(bar: float) -> Rule:
    def rule(research: Research, sealed: np.ndarray) -> dict[str, float | bool]:
        return sealed_exam(sealed, bar)

    return rule


RULES: dict[str, Rule] = {POOLED: exam} | {sealed_rule(bar): _at(bar) for bar in SEALED_BARS} | {
    forward_rule(bar): _at(bar) for bar in FORWARD_BARS}


def tally(rows: Iterable[dict[str, Any]], unnamed: Callable[[dict[str, Any]], str]
          ) -> dict[str, dict[str, int]]:
    """Verdicts counted by the rule that gave them. ``unnamed`` names the rule of a row from
    before rules had names: for the funnel's own judge that was the pooled rule."""
    out: dict[str, dict[str, int]] = {}
    for r in rows:
        counts = out.setdefault(r.get("rule") or unnamed(r), dict.fromkeys(VERDICTS, 0))
        counts[r["verdict"]] += 1
    return out
