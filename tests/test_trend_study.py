"""The trend study uses the lab hypothesis rules, and the lab uses the shared checks."""

import numpy as np
import pandas as pd
import pytest

from algua.lab import evaluate as ev
from algua.lab.data import Panel
from algua.lab.hypotheses import fut_trend_1_3_12, fut_tsmom_12m
from algua.scoring import checks
from algua.scoring import weights as wt
from algua.studies import trend


def _panel() -> Panel:
    rng = np.random.default_rng(3)
    idx = pd.date_range("2012-01-02", periods=700, freq="B", tz="UTC", name="ts")
    close = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0, 0.01, (700, 3)), axis=0)),
                         index=idx, columns=["ES", "GC", "ZN"])
    close.iloc[10:15, 1] = np.nan
    ones = close * 0 + 1
    return Panel("futures_1d", open=close, high=close, low=close, close=close, volume=ones)


def test_the_studys_rules_give_the_lab_weights():
    p = _panel()
    for module, (rule, params, _) in ((fut_tsmom_12m, trend.RULES["fut_tsmom_12m"]),
                                      (fut_trend_1_3_12, trend.RULES["fut_trend_1_3_12"])):
        assert params == module.META["params"]
        pd.testing.assert_frame_equal(rule(p.close, **params), module.weights(p, **params))


def test_the_lab_scores_with_the_shared_statistics():
    assert ev.dsr_from is checks.deflated_sharpe and ev.neighbours is checks.neighbours
    assert ev._hac_alpha is checks.hac_alpha and ev.dsr_inputs is checks.dsr_inputs


def _futures_panel() -> tuple[Panel, dict[str, pd.DataFrame]]:
    """Synthetic 800-session panel spanning the lab's 2022-12-01 validation start, with rolls."""
    rng = np.random.default_rng(4)
    idx = pd.date_range("2020-01-01", periods=800, freq="B", tz="UTC", name="ts")
    cols = ["ES", "GC", "ZN"]
    close = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0, 0.01, (800, 3)), axis=0)),
                         index=idx, columns=cols)
    volume = pd.DataFrame(rng.integers(1, 1000, (800, 3)).astype(float), index=idx, columns=cols)
    roll = pd.DataFrame(rng.random((800, 3)) < 0.02, index=idx, columns=cols)
    panel = Panel("futures_1d", open=close, high=close, low=close, close=close, volume=volume,
                  extra={"roll": roll})
    return panel, {"close": close, "volume": volume, "roll": roll}


def test_the_lab_and_the_shared_path_score_a_portfolio_identically():
    panel, frames = _futures_panel()
    rule, _, seed = trend.RULES["fut_trend_1_3_12"]
    params = {"short": 5, "mid": 21, "long": 60, "vol_window": 20}
    lab_w = ev.clean_weights(panel, fut_trend_1_3_12.weights(panel, **params))
    w = trend._positions(frames, rule, params)
    pd.testing.assert_frame_equal(w, lab_w)

    lab = ev.score(panel, lab_w, "close_to_close")
    shared = trend._scored(frames, w)
    assert shared["train"]["active"] and shared["validation"]["active"]
    for window in ("train", "validation"):
        a, b = dict(lab[window]), dict(shared[window])
        b["positive_years"] = f"{b['positive_years']}/{b.pop('years')}"
        assert a == b
    for key in ("train_sharpe_2x_cost", "turnover_per_year", "mean_gross"):
        assert lab[key] == shared[key]
    book = shared["book"]
    pd.testing.assert_series_equal(ev.net_returns(panel, lab_w, "close_to_close"), book.net(),
                                   check_names=False, atol=1e-15)
    observed = ev.train_gross_sharpe(panel, lab_w, "close_to_close")
    assert ev.placebo_p(panel, lab_w, "close_to_close", observed, seed) == wt.placebo(
        w, frames["close"], book.train(trend.VALIDATION_START), seed)
    assert ev.causal(panel, fut_trend_1_3_12.weights, params, lab_w)


def test_missing_values_are_skipped_as_pandas_skips_them():
    r = pd.Series([0.01, np.nan, -0.005, 0.02, 0.003] * 10)
    assert checks.sharpe(r) == pytest.approx(r.mean() / r.std())
    assert checks.dsr_inputs(r)["n"] == 40


def test_both_causal_checks_reject_a_rule_that_reads_the_next_session():
    panel, frames = _futures_panel()

    def peek(close: pd.DataFrame) -> pd.DataFrame:
        return np.sign(close.shift(-1) / close - 1)

    lab_w = ev.clean_weights(panel, peek(panel.close))
    assert not ev.causal(panel, lambda p: peek(p.close), {}, lab_w)
    index = frames["close"].index
    w = trend._positions(frames, peek, {})

    def until(cut: pd.Timestamp) -> pd.DataFrame:
        return trend._positions({k: v[v.index < cut] for k, v in frames.items()}, peek, {})

    assert not checks.causal(until, w, (index[400], index[640]))
    pd.testing.assert_frame_equal(panel.until(index[400]).close,
                                  frames["close"][frames["close"].index < index[400]])
