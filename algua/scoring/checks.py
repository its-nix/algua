"""Honesty checks for a return series, moved here from the lab (``algua/lab/evaluate.py``).

- ``sharpe``: mean over SD (``ddof=1``) per bar; annualise with ``sqrt(per_year)``.
- ``hac_alpha``: OLS alpha over a benchmark with Newey-West standard errors.
- ``deflated_sharpe``: Bailey and Lopez de Prado probability that the Sharpe beats the best of
  ``trials`` null trials. Pass the global trial count, never the study's own.
- ``placebo_p``: share of circular time shifts of the same positions that do at least as well
  (the random-timing control; ``score.coin_share`` is the random-direction one).
- ``neighbours`` and ``plateau``: every numeric setting moved by 20% each way must keep most of
  the result.
- ``causal``: positions must not change when later data is removed (a look-ahead detector).
- ``gate``: the lab's eight-check pass rule for a portfolio result.

The lab's undefined-statistic convention (0.0 when a series is too short or flat, kurtosis 3) is
kept here so its recorded results reproduce; do not change it to None without rescoring. One
deliberate change: missing values are skipped. The lab's ``sharpe`` did that through pandas, but
its ``dsr_inputs`` counted them in ``n`` and got a NaN skew. No lab caller passes them (net returns
are cut to live rows), so no stored result changes. Pure arithmetic: no data access, no ledger
writes.
"""

from collections.abc import Callable, Mapping, Sequence
from math import e, floor, sqrt
from statistics import median
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import kurtosis, norm, skew

EULER = 0.5772156649
PLACEBOS = 100
MIN_BARS = 30
DSR_BAR = 0.95
DSR_CHECK = "deflated_sharpe_ge_0.95"


def _finite(r: np.ndarray | pd.Series) -> np.ndarray:
    a = np.asarray(r, float)
    return a[~np.isnan(a)]  # skip missing values, as pandas does


def sharpe(r: np.ndarray | pd.Series) -> float:
    a = _finite(r)
    sd = a.std(ddof=1) if len(a) > 1 else 0.0
    return float(a.mean() / sd) if sd > 0 else 0.0


def hac_alpha(y: np.ndarray, x: np.ndarray) -> tuple[float, float]:
    """OLS ``y = a + b x`` with Newey-West errors: (alpha per bar, alpha t)."""
    n = len(y)
    if n < MIN_BARS:
        return 0.0, 0.0
    X = np.column_stack([np.ones(n), x])
    xtx_inv = np.linalg.pinv(X.T @ X)
    beta = xtx_inv @ X.T @ y
    u = y - X @ beta
    lags = floor(4 * (n / 100) ** (2 / 9))
    xu = X * u[:, None]
    s = xu.T @ xu
    for lag in range(1, lags + 1):
        g = xu[lag:].T @ xu[:-lag]
        s += (1 - lag / (lags + 1)) * (g + g.T)
    cov = xtx_inv @ s @ xtx_inv
    se = sqrt(max(cov[0, 0], 1e-30))
    return float(beta[0]), float(beta[0] / se)


def segment(net: pd.Series, bench: pd.Series, per_year: int) -> dict[str, Any]:
    """Sharpe, alpha, drawdown and years for one window of per-bar net returns."""
    if len(net) < MIN_BARS or net.std() == 0:
        return {"bars": len(net), "sharpe": 0.0, "alpha_t": 0.0, "active": False}
    b = bench.reindex(net.index).fillna(0.0)
    alpha, alpha_t = hac_alpha(net.to_numpy(), b.to_numpy())
    equity = (1 + net).cumprod()
    years = net.groupby(net.index.year).sum()
    return {
        "bars": len(net), "active": True,
        "ann_return": round(float(net.mean() * per_year), 4),
        "ann_vol": round(float(net.std() * sqrt(per_year)), 4),
        "sharpe": round(sharpe(net) * sqrt(per_year), 3),
        "alpha_ann": round(alpha * per_year, 4), "alpha_t": round(alpha_t, 2),
        "max_drawdown": round(float((equity / equity.cummax() - 1).min()), 4),
        "positive_years": int((years > 0).sum()), "years": len(years),
        "by_year": {str(k): round(float(v), 4) for k, v in years.items()},
    }


def dsr_inputs(r: np.ndarray | pd.Series) -> dict[str, float]:
    a = _finite(r)
    if len(a) < MIN_BARS or a.std() == 0:
        return {"n": len(a), "sr": 0.0, "skew": 0.0, "kurt": 3.0}
    return {"n": len(a), "sr": sharpe(a), "skew": float(skew(a)),
            "kurt": float(kurtosis(a, fisher=False))}


def deflated_sharpe(inputs: Mapping[str, float], trials: int) -> float:
    """Probability that the per-bar Sharpe beats the expected best of ``trials`` null trials.
    0.0 when undefined (the lab convention, kept for reproduction)."""
    n, sr = int(inputs["n"]), inputs["sr"]
    if n < MIN_BARS or sr == 0:
        return 0.0
    sr0 = 0.0
    if trials > 1:
        z1, z2 = norm.ppf(1 - 1 / trials), norm.ppf(1 - 1 / (trials * e))
        sr0 = sqrt(1 / n) * ((1 - EULER) * z1 + EULER * z2)
    denom = sqrt(max(1 - inputs["skew"] * sr + (inputs["kurt"] - 1) / 4 * sr**2, 1e-12))
    return round(float(norm.cdf((sr - sr0) * sqrt(n - 1) / denom)), 4)


def placebo_p(positions: np.ndarray, forward: np.ndarray, observed: float, seed: int,
              runs: int = PLACEBOS) -> float:
    """Share of circular shifts of ``positions`` (bars x markets) whose gross per-bar Sharpe
    against the unshifted ``forward`` returns reaches ``observed``. Shifts skip the outer 10%."""
    rng = np.random.default_rng(seed)
    n = len(positions)
    if n < 50:
        return 1.0
    better = 0
    for _ in range(runs):
        shifted = np.roll(positions, int(rng.integers(n // 10, n - n // 10)), axis=0)
        r = (shifted * forward).sum(axis=1)
        sd = r.std(ddof=1)
        better += int(sd > 0 and r.mean() / sd >= observed - 1e-9)
    return round((1 + better) / (1 + runs), 4)


def neighbours(params: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Each numeric setting at 80% and 120% (integers move by at least one)."""
    out = []
    for key, value in params.items():
        if isinstance(value, bool) or not isinstance(value, int | float):
            continue
        for pct in (0.8, 1.2):
            moved = value * pct
            if isinstance(value, int):
                moved = int(round(moved))
                if moved == value:
                    moved = value + (1 if pct > 1 else -1)
            out.append({**params, key: moved})
    return out


def plateau(neighbour_sharpes: Sequence[float], base_sharpe: float) -> bool:
    """At least 80% of neighbours positive and their median at least half the base Sharpe."""
    s = list(neighbour_sharpes)
    return bool(s) and sum(x > 0 for x in s) >= 0.8 * len(s) and median(s) >= 0.5 * base_sharpe


def causal(positions: Callable[[pd.Timestamp], pd.DataFrame], full: pd.DataFrame,
           cuts: Sequence[pd.Timestamp]) -> bool:
    """``positions(cut)`` recomputes the positions from data before ``cut`` only; they must
    equal ``full`` on those rows."""
    for cut in cuts:
        part = positions(cut)
        a = full.loc[part.index].to_numpy()
        if not np.allclose(a, part.to_numpy(), atol=1e-9, equal_nan=True):
            return False
    return True


def gate(train: Mapping[str, Any], validation: Mapping[str, Any], double_cost_sharpe: float,
         neighbour_sharpes: Sequence[float], placebo: float, dsr: float,
         is_causal: bool) -> dict[str, bool]:
    """The lab's pass rule: a survivor passes every check."""
    return {
        "causal": is_causal,
        "active": bool(train.get("active")),
        "train_net_positive_at_2x_cost": double_cost_sharpe > 0,
        "train_alpha_t_ge_2": train.get("alpha_t", 0) >= 2,
        "beats_placebo_p_le_0.05": placebo <= 0.05,
        "plateau": plateau(neighbour_sharpes, train.get("sharpe", 0)),
        DSR_CHECK: dsr >= DSR_BAR,
        "validation_positive": validation.get("sharpe", 0) > 0
        and validation.get("alpha_ann", 0) > 0,
    }
