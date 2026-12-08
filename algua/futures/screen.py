"""The research screen for idea-ledger results, as named versions.

The ledger stores raw measurements (per-partition reports and daily net cents), so any screen
version can be applied to every idea and every calibration run without rescoring. A version is
changed only from planted-edge calibration (``screen_calibration``), never from which real ideas
would pass (spec ``docs/superpowers/specs/2026-12-08-self-improving-futures-funnel.md`` rule 4).
"""

from collections.abc import Callable
from statistics import NormalDist
from typing import Any

ALPHA = 0.05

Partitions = dict[str, Any]  # "train"/"validation" -> report from intraday_search
Daily = dict[str, dict[str, int]]  # partition -> ISO date -> net cents
Screen = Callable[[Partitions, Daily, int], dict[str, bool]]


def t_bar(trials: int) -> float:
    """One-sided Bonferroni z for ALPHA across every futures variant ever scored."""
    return round(NormalDist().inv_cdf(1 - ALPHA / max(trials, 1)), 2)


def screen_v1(parts: Partitions, daily: Daily, trials: int) -> dict[str, bool]:
    """Adopted 2026-12-06: Bonferroni t bar over all variants; deletion over all sessions."""
    tr, va = parts["train"], parts["validation"]
    return {
        "train_net_positive": tr["net_usd"] > 0,
        "train_t_at_bar": (tr.get("daily_t_stat") or 0) >= t_bar(trials),
        "beats_random_control": tr["excess_over_control_usd"] > 0,
        "neighbour_plateau": bool(tr["plateau"]),
        "deletion_robust": tr["robustness"] == "pass",
        "validation_net_positive": va["net_usd"] > 0,
    }


SCREENS: dict[str, Screen] = {"v1": screen_v1}
CURRENT = "v1"


def evaluate(parts: Partitions, daily: Daily, trials: int, version: str = CURRENT) -> dict:
    """Ordered check -> passed for one scored variant under the named screen version."""
    return SCREENS[version](parts, daily, trials)
