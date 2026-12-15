"""Proof that the shared data layer and scorer give the recorded results of past tests.

Each entry is a number already published in ``docs/research`` (or the stored result file it came
from), at the precision it was recorded. ``check`` reruns the study on the new layer and reports
every number that moved. A reproduction reads only what the original test read, so nothing new is
learned about validation and nothing is added to a trial ledger.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from algua.studies import (
    auction_cycle,
    daily_panel,
    intraday_momentum,
    opening_range,
    release_days,
    trend,
)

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


def _part(part: str, *prefix: str, **values: float) -> Expected:
    return [(("results", *prefix, part, k), v, _tolerance(k)) for k, v in values.items()]


# docs/research/2026-12-13-faithful-tests-preregistration.md, result of test 2 (stored run).
AUCTION: Expected = [
    *_part("train", sessions=3417, active_days=1617, t=-0.699, gross_t=-0.058,
           net_bp_per_active_day=-0.48, net_return=-0.0999, t_before_2017=-0.384,
           t_from_2017=-0.601, legs=324, gross_bp_short_leg=0.91, gross_bp_long_leg=-1.01),
    *_part("validation", sessions=254, active_days=120, t=0.93, gross_t=1.087,
           net_bp_per_active_day=3.74, net_return=0.0431, legs=24),
]

# Same preregistration, result of test 1 (stored run).
RELEASE: Expected = [
    *_part("train", sessions=3281, active_days=400, t=0.577, gross_t=1.163,
           net_bp_per_active_day=4.9, net_return=0.1298, t_before_2017=-0.142,
           t_from_2017=0.858, trades=386, gross_bp_fomc=11.91, gross_bp_cpi=0.64,
           gross_bp_nfp=10.32),
    *_part("validation", sessions=251, active_days=31, t=0.846, gross_t=0.923,
           net_bp_per_active_day=15.45, net_return=0.0458, trades=30),
    (("results", "roll_gaps"), 36, 0.0),
]

# docs/research/2026-12-13-orb-reproduction-preregistration.md, result (stored run).
OPENING_RANGE: Expected = [
    *_part("train", "mes", sessions=3270, active_days=3135, t=-3.675, gross_t=1.784,
           net_bp_per_active_day=-2.91, net_return=-0.9134, t_before_2017=-4.453,
           t_from_2017=-1.168),
    *_part("validation", "mes", sessions=251, t=-1.838, net_return=-0.0855),
    *_part("train", "nq", sessions=3457, active_days=3404, t=-0.173, gross_t=2.644,
           net_bp_per_active_day=-0.17, net_return=-0.058, t_before_2017=-1.858,
           t_from_2017=1.055),
    *_part("validation", "nq", sessions=258, t=0.622, net_return=0.0497),
    (("results", "mes", "train", "mean_r"), -0.304, 0.0005),
    (("results", "mes", "train", "win_rate"), 0.198, 0.0005),
    (("results", "nq", "train", "mean_r"), -0.082, 0.0005),
    (("results", "nq", "train", "win_rate"), 0.225, 0.0005),
    (("results", "mes", "coin_share_reaching_train_t"), 0.005, 0.0005),
    (("results", "nq", "coin_share_reaching_train_t"), 0.0, 0.0005),
]

# The panel behind docs/research/2026-12-08-futures-trend-preregistration.md (3,732 sessions,
# 2010-06-07 to 2024-11-25), from the stored lab copy on 2026-12-14. Sums, rolls and volumes hold
# on any platform; the content hash only for the libraries it was taken with (PANEL_PLATFORM).
PANEL_HASH = "4f8e1235a204fba93648686ceb1607a4569b2e16bd4eaede7959c1b832f8cb34"
PANEL_PLATFORM = "pandas 2.3.3, numpy 2.4.6, pyarrow 23.0.1, Darwin arm64"
_SUMS = {"ES": 11931185.63, "GC": 5296076.85, "CL": 161843.46, "NG": 4353.69, "6E": 4092.87,
         "6J": 32.71, "ZN": 544565.77, "HG": 11159.4}
_ROLLS = {"ES": 59, "GC": 71, "CL": 174, "NG": 176, "6E": 58, "6J": 58, "ZN": 57, "HG": 72}
_VOLUME = {"ES": 4956802714, "GC": 644188173, "CL": 1193137024, "NG": 377431275,
           "6E": 765889530, "6J": 460312994, "ZN": 4564786479, "HG": 204875642}
PANEL: Expected = [
    (("results", "sessions"), 3732, 0.0),
    *[(("results", "close_sum", m), v, 0.005) for m, v in _SUMS.items()],
    *[(("results", "rolls", m), v, 0.0) for m, v in _ROLLS.items()],
    *[(("results", "volume", m), v, 0.0) for m, v in _VOLUME.items()],
]


def _trend(rid: str, train: dict[str, float], validation: dict[str, float],
           extra: dict[str, float], neighbours: list[float], gate: str) -> Expected:
    """Sharpes and exposure recorded to 3 places, alpha t and turnover to 2, the rest to 4."""

    def tol(key: str) -> float:
        if key in ("bars", "positive_years", "years"):
            return 0.0
        if key in ("alpha_t", "turnover_per_year"):
            return 0.005
        return 0.0005 if key in ("sharpe", "train_sharpe_2x_cost", "mean_gross") else 0.00005

    p = ("results", rid)
    names = ("causal", "active", "train_net_positive_at_2x_cost", "train_alpha_t_ge_2",
             "beats_placebo_p_le_0.05", "plateau", "deflated_sharpe_ge_0.95",
             "validation_positive")
    return [*[((*p, "train", k), v, tol(k)) for k, v in train.items()],
            *[((*p, "validation", k), v, tol(k)) for k, v in validation.items()],
            *[((*p, k), v, tol(k)) for k, v in extra.items()],
            *[((*p, "neighbour_train_sharpes", str(i)), v, 0.0005)
              for i, v in enumerate(neighbours)],
            *[((*p, "checks", k), float(c), 0.0) for k, c in zip(names, gate, strict=True)]]


# docs/research/2026-12-08-futures-trend-preregistration.md, from the lab ledger's stored result
# (both rules scored 2026-12-08T06:50:42Z, 244 trials at scoring). Gate: one digit per check.
TREND: Expected = [
    *_trend("fut_tsmom_12m",
            {"bars": 3218, "sharpe": 0.416, "alpha_t": 1.6, "alpha_ann": 0.0219,
             "ann_return": 0.0199, "ann_vol": 0.0478, "max_drawdown": -0.1418,
             "positive_years": 7, "years": 13},
            {"bars": 512, "sharpe": -0.129, "alpha_t": -0.37, "alpha_ann": -0.0122},
            {"train_sharpe_2x_cost": 0.282, "turnover_per_year": 12.87, "mean_gross": 0.932,
             "placebo_p": 0.2277, "deflated_sharpe": 0.0916},
            [0.536, 0.125, 0.406, 0.427], "11100100"),
    *_trend("fut_trend_1_3_12",
            {"bars": 3218, "sharpe": 0.208, "alpha_t": 1.59, "alpha_ann": 0.0171,
             "ann_return": 0.0084, "ann_vol": 0.0405, "max_drawdown": -0.1134,
             "positive_years": 8, "years": 13},
            {"bars": 512, "sharpe": -0.501, "alpha_t": -0.98, "alpha_ann": -0.0223},
            {"train_sharpe_2x_cost": -0.041, "turnover_per_year": 28.06, "mean_gross": 0.62,
             "placebo_p": 0.2475, "deflated_sharpe": 0.0189},
            [0.241, 0.162, 0.182, 0.132, 0.237, 0.093, 0.194, 0.214], "11000100"),
    # The shared summary's train t values, recorded to 2 places in the reproduction note.
    *[(("results", rid, "shared", "train", k), v, 0.005)
      for rid, values in (("fut_tsmom_12m", (1.49, 1.01, 0.81)),
                          ("fut_trend_1_3_12", (0.75, -0.15, -0.14)))
      for k, v in zip(("t", "double_cost_t", "best_days_removed_t"), values, strict=True)],
]

STUDIES: dict[str, tuple[Callable[..., dict[str, Any]], Expected]] = {
    "intraday_momentum": (intraday_momentum.run, MOMENTUM),
    "auction_cycle": (auction_cycle.run, AUCTION),
    "release_days": (release_days.run, RELEASE),
    "opening_range": (opening_range.run, OPENING_RANGE),
    "daily_panel": (daily_panel.run, PANEL),
    "trend": (trend.run, TREND),
}


def _get(result: dict[str, Any], path: tuple[str, ...]) -> Any:
    for key in path:
        if isinstance(result, list) and key.isdigit() and int(key) < len(result):
            result = result[int(key)]
        elif isinstance(result, dict) and key in result:
            result = result[key]
        else:
            return None
    return result


def compare(result: dict[str, Any], expected: Expected) -> list[dict[str, Any]]:
    """Every recorded number the result does not match."""
    moved = []
    for path, want, tol in expected:
        got = _get(result, path)
        try:
            flags = [isinstance(x, (bool, np.bool_)) for x in (got, want)]
            near = (flags[0] == flags[1]  # True is not the number 1
                    and abs(float(got) - want) <= tol + 1e-9)  # NaN never matches
        except (TypeError, ValueError):
            near = False
        if not near:
            moved.append({"value": "/".join(path), "recorded": want, "now": got})
    return moved


def check(raw: Path, cache: Path | None = None, only: list[str] | None = None) -> dict[str, Any]:
    unknown = sorted(set(only or ()) - set(STUDIES))
    if unknown:
        raise ValueError(f"unknown study {', '.join(unknown)}; known: {', '.join(STUDIES)}")
    out: dict[str, Any] = {}
    for name, (run, expected) in STUDIES.items():
        if only and name not in only:
            continue
        try:
            out[name] = _one(name, run(raw, cache), expected)
        except Exception as exc:  # noqa: BLE001 - one broken study must not hide the others
            out[name] = {"reproduces": False, "checked": len(expected), "moved": [],
                         "error": f"{type(exc).__name__}: {exc}"}
    return {"reproduces": bool(out) and all(v["reproduces"] for v in out.values()),
            "studies": out}


def _one(name: str, result: dict[str, Any], expected: Expected) -> dict[str, Any]:
    moved = compare(result, expected)
    result_hash = None
    if name == "daily_panel":
        same = result["results"]["content_hash"] == PANEL_HASH
        if result["results"]["platform"] == PANEL_PLATFORM and not same:
            moved.append({"value": "results/content_hash", "recorded": PANEL_HASH,
                          "now": result["results"]["content_hash"]})
        result_hash = "identical" if same else (
            "differs" if result["results"]["platform"] == PANEL_PLATFORM
            else "not comparable on this platform")
    row = {"reproduces": not moved, "checked": len(expected), "moved": moved,
           "data": result.get("data")}
    if result_hash is not None:
        row["content_hash"] = result_hash
    return row
