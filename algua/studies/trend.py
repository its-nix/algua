"""The 2026-12-08 multi-market trend test, rerun on the shared data layer and scorer.

``docs/research/2026-12-08-futures-trend-preregistration.md``: two preregistered rules on eight
futures markets, scored once by the lab. The rules below are the lab's hypothesis files
(``algua/lab/hypotheses/fut_tsmom_12m.py`` and ``fut_trend_1_3_12.py``) with the panel's close
passed in directly; ``tests/test_trend_study.py`` checks they give the lab's weights.

Kept from the lab so the result reproduces: train is 2010 to 2022-12-01 and validation from then
to the sealed start; 3 bps a side plus a round trip on rolls; 100 placebo shifts seeded from each
rule's recorded code hash; the deflated Sharpe at the 244 trials the lab ledger held when the
rules were scored.
"""

from datetime import date
from math import sqrt
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from algua.markets import daily
from algua.markets.specs import Window
from algua.scoring import checks, score
from algua.scoring import weights as wt

ROOTS = ("ES", "GC", "CL", "NG", "6E", "6J", "ZN", "HG")
BENCHMARK = "ES"
VALIDATION_START = date(2022, 12, 1)
COST_BPS = 3.0
PER_YEAR = 252
TRIALS = 244  # the lab ledger's count when both rules were scored (2026-12-08)


def tsmom_12m(close: pd.DataFrame, lookback: int, vol_window: int) -> pd.DataFrame:
    signal = np.sign(close / close.shift(lookback) - 1)
    inv_vol = 1 / close.pct_change(fill_method=None).rolling(vol_window).std()
    inv_vol = inv_vol.where(signal.notna())
    return signal * inv_vol.div(inv_vol.sum(axis=1), axis=0)


def trend_1_3_12(close: pd.DataFrame, short: int, mid: int, long: int,
                 vol_window: int) -> pd.DataFrame:
    signs = [np.sign(close / close.shift(n) - 1) for n in (short, mid, long)]
    signal = (signs[0] + signs[1] + signs[2]) / 3  # NaN until the 12-month signal exists
    inv_vol = 1 / close.pct_change(fill_method=None).rolling(vol_window).std()
    inv_vol = inv_vol.where(signal.notna())
    return signal * inv_vol.div(inv_vol.sum(axis=1), axis=0)


# id -> (rule, preregistered settings, placebo seed = first 8 hex digits of the lab code hash)
RULES = {
    "fut_tsmom_12m": (tsmom_12m, {"lookback": 252, "vol_window": 60}, 0x72F9F950),
    "fut_trend_1_3_12": (trend_1_3_12, {"short": 21, "mid": 63, "long": 252, "vol_window": 60},
                         0x7216E1AA),
}


def _positions(frames: dict[str, pd.DataFrame], rule, params: dict) -> pd.DataFrame:
    close, volume = frames["close"], frames["volume"]
    return wt.clean(rule(close, **params), close, volume)


def _scored(frames: dict[str, pd.DataFrame], w: pd.DataFrame) -> dict[str, Any]:
    close = frames["close"]
    b = wt.book(w, close, COST_BPS, frames["roll"])
    bench = close[BENCHMARK].pct_change(fill_method=None).shift(-1)
    train, val = b.train(VALIDATION_START), b.validation(VALIDATION_START)
    net = b.net()
    return {
        "book": b, "train_net": net[train],
        "train": checks.segment(net[train], bench, PER_YEAR),
        "validation": checks.segment(net[val], bench, PER_YEAR),
        "train_sharpe_2x_cost": round(checks.sharpe(b.net(2.0)[train]) * sqrt(PER_YEAR), 3),
        "turnover_per_year": round(float(w.diff().abs().sum(axis=1).mean() * PER_YEAR), 2),
        "mean_gross": round(float(w.abs().sum(axis=1).mean()), 3),
    }


def evaluate(frames: dict[str, pd.DataFrame], rule, params: dict, seed: int,
             trials: int = TRIALS) -> dict[str, Any]:
    w = _positions(frames, rule, params)
    base = _scored(frames, w)
    near = [_scored(frames, _positions(frames, rule, p))["train"].get("sharpe", 0.0)
            for p in checks.neighbours(params)]
    index = frames["close"].index

    def until(cut: pd.Timestamp) -> pd.DataFrame:
        return _positions({k: v[v.index < cut] for k, v in frames.items()}, rule, params)

    is_causal = checks.causal(until, w, (index[len(index) // 2], index[int(len(index) * 0.8)]))
    b: wt.Book = base.pop("book")
    placebo = wt.placebo(w, frames["close"], b.train(VALIDATION_START), seed)
    inputs = checks.dsr_inputs(base.pop("train_net"))
    dsr = checks.deflated_sharpe(inputs, max(trials, 1 + len(near)))
    gate = checks.gate(base["train"], base["validation"], base["train_sharpe_2x_cost"], near,
                       placebo, dsr, is_causal)
    window = Window(validation_start=VALIDATION_START)
    return {**base, "neighbour_train_sharpes": near, "placebo_p": placebo,
            "deflated_sharpe": dsr, "dsr_inputs": inputs, "causal": is_causal,
            "trials": max(trials, 1 + len(near)),
            "checks": {k: int(v) for k, v in gate.items()},
            "verdict": "survivor" if all(gate.values()) else "rejected",
            "shared": score.score(b.daily(), window)}


def run(raw: Path, cache: Path | None = None) -> dict[str, Any]:
    frames, prints = daily.panel(raw, ROOTS, cache=cache)
    results = {rid: evaluate(frames, rule, params, seed)
               for rid, (rule, params, seed) in RULES.items()}
    return {"evidence": "reproduction", "sealed": "not read", "results": results, "data": prints}
