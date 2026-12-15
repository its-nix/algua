"""Score one hypothesis variant: net returns, controls, robustness, multiple testing, verdict.

Convention: ``weights`` row t is decided with data up to bar t's close and earns bar t's forward
return. ``close_to_close`` holds from close t to close t+1 and pays turnover. ``overnight`` holds
close t -> open t+1 and ``intraday`` open t+1 -> close t+1; both pay a full round trip each bar.
Gross exposure is capped at 1 per bar so results are comparable across hypotheses.
"""

from math import sqrt
from typing import Any

import numpy as np
import pandas as pd

from algua.lab.data import TRAIN_END, Panel
from algua.scoring import checks as shared

MODES = ("close_to_close", "overnight", "intraday")
PLACEBOS = shared.PLACEBOS


def forward_returns(panel: Panel, mode: str) -> pd.DataFrame:
    c, o = panel.close, panel.open
    if mode == "close_to_close":
        r = c.shift(-1) / c - 1
    elif mode == "overnight":
        r = o.shift(-1) / c - 1
    elif mode == "intraday":
        r = c.shift(-1) / o.shift(-1) - 1
    else:
        raise ValueError(f"mode must be one of {MODES}")
    return r


# Minimum 20-bar median traded value (USD) before a symbol may be held: stale, thin prices
# (e.g. 1990s country ETFs) otherwise manufacture reversal and lead-lag "edges".
MIN_DOLLAR_VOLUME = {"etf_1d": 5e6, "crypto_1d": 2e7, "crypto_1h": 1e6, "futures_1d": 0.0}


def tradable(panel: Panel) -> pd.DataFrame:
    dollars = panel.volume if panel.name.startswith("crypto") else panel.close * panel.volume
    liquid = dollars.rolling(20, min_periods=5).median() >= MIN_DOLLAR_VOLUME[panel.name]
    return liquid & panel.close.notna()


def clean_weights(panel: Panel, weights: pd.DataFrame) -> pd.DataFrame:
    w = weights.reindex(index=panel.close.index, columns=panel.close.columns)
    w = w.astype(float).fillna(0.0).where(tradable(panel), 0.0)  # missing or illiquid: no trade
    gross = w.abs().sum(axis=1)
    return w.div(gross.where(gross > 1, 1.0), axis=0)


def net_returns(panel: Panel, w: pd.DataFrame, mode: str, cost_mult: float = 1.0) -> pd.Series:
    fwd = forward_returns(panel, mode)
    live = fwd.notna().any(axis=1)  # the last research bar has no forward return
    gross = (w * fwd.fillna(0.0)).sum(axis=1)
    if mode == "close_to_close":
        turnover = w.diff().abs().sum(axis=1)
        turnover.iloc[0] = w.iloc[0].abs().sum()
    else:
        turnover = 2 * w.abs().sum(axis=1)
    net = gross - turnover * panel.cost_bps * cost_mult / 1e4
    if "roll" in panel.extra:  # the position held into a roll day pays a round trip
        rolls = panel.extra["roll"].shift(-1, fill_value=False).reindex_like(w).fillna(False)
        net = net - (w.abs() * rolls).sum(axis=1) * 2 * panel.cost_bps * cost_mult / 1e4
    if "funding" in panel.extra and mode == "close_to_close":
        net = net - (w * panel.extra["funding"].reindex_like(w).fillna(0.0)).sum(axis=1)
    return net[live]


# The statistics live in the shared scorer (algua/scoring/checks.py); the lab keeps its names.
_sharpe = shared.sharpe
_hac_alpha = shared.hac_alpha
dsr_inputs = shared.dsr_inputs
dsr_from = shared.deflated_sharpe
neighbours = shared.neighbours


def segment_metrics(net: pd.Series, bench: pd.Series, per_year: int) -> dict[str, Any]:
    if len(net) < 30 or net.std() == 0:
        return {"bars": len(net), "sharpe": 0.0, "alpha_t": 0.0, "active": False}
    b = bench.reindex(net.index).fillna(0.0)
    alpha, alpha_t = _hac_alpha(net.to_numpy(), b.to_numpy())
    equity = (1 + net).cumprod()
    years = net.groupby(net.index.year).sum()
    return {
        "bars": len(net),
        "active": True,
        "ann_return": round(float(net.mean() * per_year), 4),
        "ann_vol": round(float(net.std() * sqrt(per_year)), 4),
        "sharpe": round(_sharpe(net) * sqrt(per_year), 3),
        "alpha_ann": round(alpha * per_year, 4),
        "alpha_t": round(alpha_t, 2),
        "max_drawdown": round(float((equity / equity.cummax() - 1).min()), 4),
        "positive_years": f"{int((years > 0).sum())}/{len(years)}",
        "by_year": {str(k): round(float(v), 4) for k, v in years.items()},
    }


def train_mask(index: pd.Index) -> np.ndarray:
    """Rows whose forward return is realised before validation starts (no boundary bleed)."""
    nxt = pd.Series(index, index=index).shift(-1)
    return (nxt < TRAIN_END).to_numpy()


def validation_mask(index: pd.Index) -> np.ndarray:
    return np.asarray(index >= TRAIN_END)


def deflated_sharpe(r: pd.Series, trials: int) -> float:
    return dsr_from(dsr_inputs(r), trials)


def train_gross_sharpe(panel: Panel, w: pd.DataFrame, mode: str) -> float:
    train = train_mask(w.index)
    fwd = forward_returns(panel, mode)[train].fillna(0.0)
    r = (w[train] * fwd).sum(axis=1)
    sd = r.std(ddof=1)
    return float(r.mean() / sd) if sd > 0 else 0.0


def placebo_p(panel: Panel, w: pd.DataFrame, mode: str, observed: float, seed: int) -> float:
    """Share of circular time shifts of the same weights that do at least as well on train."""
    train = train_mask(w.index)
    fwd = forward_returns(panel, mode)[train].fillna(0.0).to_numpy()
    return shared.placebo_p(w[train].to_numpy(), fwd, observed, seed, PLACEBOS)


def causal(panel: Panel, fn, params: dict, full: pd.DataFrame) -> bool:
    """Weights must not change when future bars are removed (look-ahead detector)."""
    index = panel.close.index

    def until(cut: pd.Timestamp) -> pd.DataFrame:
        return clean_weights(panel.until(cut), fn(panel.until(cut), **params))

    return shared.causal(until, full, (index[len(index) // 2], index[int(len(index) * 0.8)]))


def score(panel: Panel, w: pd.DataFrame, mode: str) -> dict[str, Any]:
    net = net_returns(panel, w, mode)
    stressed = net_returns(panel, w, mode, cost_mult=2.0)
    bench = panel.close[panel.benchmark].pct_change().shift(-1)
    per_year = panel.periods_per_year
    train = pd.Series(train_mask(w.index), index=w.index).reindex(net.index).to_numpy()
    val = validation_mask(net.index)
    return {
        "train": segment_metrics(net[train], bench, per_year),
        "validation": segment_metrics(net[val], bench, per_year),
        "train_sharpe_2x_cost": round(_sharpe(stressed[train]) * sqrt(per_year), 3),
        "turnover_per_year": round(float(w.diff().abs().sum(axis=1).mean() * per_year), 2),
        "mean_gross": round(float(w.abs().sum(axis=1).mean()), 3),
        "_train_net": net[train],
    }


def checks(base: dict, neighbour_sharpes: list[float], placebo: float, dsr: float,
           is_causal: bool) -> dict[str, bool]:
    return shared.gate(base["train"], base["validation"], base["train_sharpe_2x_cost"],
                       neighbour_sharpes, placebo, dsr, is_causal)


DSR_CHECK = "deflated_sharpe_ge_0.95"


def decide(result: dict[str, Any], total_trials: int) -> tuple[str, list[str]]:
    """Verdict with the deflated Sharpe re-evaluated at the CURRENT global trial count."""
    found = dict(result["checks"])
    found[DSR_CHECK] = dsr_from(result["dsr_inputs"], total_trials) >= 0.95
    failed = [k for k, ok in found.items() if not ok]
    return ("survivor" if not failed else "rejected"), failed
