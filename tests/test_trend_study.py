"""The trend study uses the lab hypothesis rules, and the lab uses the shared checks."""

import numpy as np
import pandas as pd

from algua.lab import evaluate as ev
from algua.lab.data import Panel
from algua.lab.hypotheses import fut_trend_1_3_12, fut_tsmom_12m
from algua.scoring import checks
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
