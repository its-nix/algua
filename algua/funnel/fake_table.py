"""Pass rates per cell of the fake-idea runs (``fakes``, ``scrambled``), with 95% upper bounds."""

from collections.abc import Sequence
from typing import Any

ROUNDS = 3  # refinement rounds of the preregistered run, each screened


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
