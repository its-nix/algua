"""Proof that the shared data layer and scorer give the recorded results of past tests.

Each entry is a number already published in ``docs/research`` (or the stored result file it came
from), at the precision it was recorded. ``check`` reruns the study on the new layer and reports
every number that moved. A reproduction reads only what the original test read, so nothing new is
learned about validation and nothing is added to a trial ledger.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from algua.studies import auction_cycle, intraday_momentum

# (path into the study result, recorded value, tolerance: half a unit of the last recorded digit)
Expected = list[tuple[tuple[str, ...], float, float]]


def _momentum(root: str, gross_bp, gross_t, cost_bp, net_bp, net_t, t_tol=0.005) -> Expected:
    p = ("results", root)
    return [((*p, "gross_bp_per_active_day"), gross_bp, 0.005),
            ((*p, "gross_active_t"), gross_t, t_tol),
            ((*p, "cost_bp_per_active_day"), cost_bp, 0.005),
            ((*p, "net_bp_per_active_day"), net_bp, 0.005),
            ((*p, "active_t"), net_t, t_tol)]


# docs/research/2026-12-14-intraday-momentum-cost-check.md, table "Result".
MOMENTUM: Expected = [
    *_momentum("MNQ", 1.59, 2.77, 2.37, -0.78, -1.36),
    *_momentum("ZN", 0.49, 4.46, 2.72, -2.23, -20.3, 0.05),
    *_momentum("6E", 0.10, 0.63, 1.05, -0.95, -5.95),
    *_momentum("6J", -0.13, -0.83, 1.33, -1.46, -9.27),
    *_momentum("CL", 2.27, 1.77, 3.62, -1.35, -1.05),
    *_momentum("NG", 4.89, 3.79, 7.50, -2.61, -2.02),
    *_momentum("GC", 0.59, 2.30, 1.59, -1.00, -3.88),
    *_momentum("HG", -0.28, -0.83, 3.60, -3.89, -11.4, 0.05),
    (("results", "portfolio_equal_risk", "gross_t"), 4.7, 0.05),
    (("results", "portfolio_equal_risk", "net_t"), -17.5, 0.05),
]


def _tolerance(key: str) -> float:
    if key in ("sessions", "active_days", "legs", "trades"):
        return 0.0
    if key == "net_return":
        return 0.00005  # recorded to 4 places
    return 0.005 if "bp" in key else 0.0005  # bp to 2 places, t to 3


def _part(part: str, **values: float) -> Expected:
    return [(("results", part, k), v, _tolerance(k)) for k, v in values.items()]


# docs/research/2026-12-13-faithful-tests-preregistration.md, result of test 2 (stored run).
AUCTION: Expected = [
    *_part("train", sessions=3417, active_days=1617, t=-0.699, gross_t=-0.058,
           net_bp_per_active_day=-0.48, net_return=-0.0999, t_before_2017=-0.384,
           t_from_2017=-0.601, legs=324, gross_bp_short_leg=0.91, gross_bp_long_leg=-1.01),
    *_part("validation", sessions=254, active_days=120, t=0.93, gross_t=1.087,
           net_bp_per_active_day=3.74, net_return=0.0431, legs=24),
]

STUDIES: dict[str, tuple[Callable[..., dict[str, Any]], Expected]] = {
    "intraday_momentum": (intraday_momentum.run, MOMENTUM),
    "auction_cycle": (auction_cycle.run, AUCTION),
}


def _get(result: dict[str, Any], path: tuple[str, ...]) -> Any:
    for key in path:
        result = result[key]
    return result


def compare(result: dict[str, Any], expected: Expected) -> list[dict[str, Any]]:
    """Every recorded number the result does not match."""
    moved = []
    for path, want, tol in expected:
        got = _get(result, path)
        if got is None or abs(float(got) - want) > tol:
            moved.append({"value": "/".join(path), "recorded": want, "now": got})
    return moved


def check(raw: Path, cache: Path | None = None, only: list[str] | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, (run, expected) in STUDIES.items():
        if only and name not in only:
            continue
        result = run(raw, cache)
        moved = compare(result, expected)
        out[name] = {"reproduces": not moved, "checked": len(expected), "moved": moved,
                     "data": result["data"]}
    return {"reproduces": all(v["reproduces"] for v in out.values()), "studies": out}
