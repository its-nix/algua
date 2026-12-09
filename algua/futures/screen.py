"""The research screen for idea-ledger results, as named versions.

The ledger stores raw measurements (per-partition reports and daily net cents), so any screen
version can be applied to every idea and every calibration run without rescoring. A version is
changed only from planted-edge calibration (``screen_calibration``), never from which real ideas
would pass (spec ``docs/superpowers/specs/2026-12-08-self-improving-futures-funnel.md`` rule 4).
"""

from collections.abc import Callable
from math import ceil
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


# Set only from `screen_calibration.choose_t`:
# docs/research/2026-12-08-screen-v2-preregistration.md
V2_T_MIN: float | None = 2.8  # Result 2, 2026-12-09


def deletion_active(daily: dict[str, int]) -> bool:
    """Profitable without the best ceil(5%) of active sessions, without any one calendar quarter,
    and in at least three of four chronological blocks (all sessions, zero days included)."""
    days = sorted(daily)
    values = [daily[d] for d in days]
    active = sorted((v for v in values if v), reverse=True)
    total = sum(values)
    if not active or total <= sum(active[: ceil(len(active) * 0.05)]):
        return False
    quarters: dict[str, int] = {}
    for d, v in zip(days, values, strict=True):
        key = f"{d[:4]}Q{(int(d[5:7]) - 1) // 3}"
        quarters[key] = quarters.get(key, 0) + v
    if len(quarters) < 4 or any(total <= q for q in quarters.values()):
        return False
    n = len(values)
    blocks = [sum(values[n * i // 4 : n * (i + 1) // 4]) for i in range(4)]
    return sum(b > 0 for b in blocks) >= 3


def checks_v2(parts: Partitions, daily: Daily, t_min: float) -> dict[str, bool]:
    tr = parts["train"]
    return {
        "train_net_positive": tr["net_usd"] > 0,
        "train_t_at_bar": (tr.get("daily_t_stat") or 0) >= t_min,
        "beats_random_control": tr["excess_over_control_usd"] > 0,
        "neighbour_plateau": bool(tr["plateau"]),
        "deletion_robust": deletion_active(daily.get("train", {})),
    }


def screen_v2(parts: Partitions, daily: Daily, trials: int) -> dict[str, bool]:
    """Preregistered 2026-12-08: fixed calibrated t; deletion over active sessions; validation
    reported, not required."""
    if V2_T_MIN is None:
        raise ValueError("screen v2 has no calibrated T* yet (run screen-choose-t)")
    return checks_v2(parts, daily, V2_T_MIN)


SCREENS: dict[str, Screen] = {"v1": screen_v1, "v2": screen_v2}
CURRENT = "v2"


def current_t_bar(trials: int) -> float:
    """The t a variant needs under the current screen (v1 rises with trials; v2 is fixed)."""
    if CURRENT == "v1":
        return t_bar(trials)
    assert V2_T_MIN is not None
    return V2_T_MIN


def evaluate(parts: Partitions, daily: Daily, trials: int, version: str = CURRENT) -> dict:
    """Ordered check -> passed for one scored variant under the named screen version."""
    return SCREENS[version](parts, daily, trials)
