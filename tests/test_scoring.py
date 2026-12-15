"""The shared scorer's statistics and honesty checks."""

from datetime import date, timedelta
from math import sqrt

import numpy as np
import pytest

from algua.scoring.score import BEST_DAYS, Daily, coin_share, score, summary, t_stat, verdict
from algua.studies.auction_cycle import positions


def _days(n: int, start: date = date(2016, 12, 1)) -> list[date]:
    return [start + timedelta(days=i) for i in range(n)]


def test_t_is_over_every_session_with_flat_days_as_zero():
    x = np.array([0.01, 0.0, -0.005, 0.02, 0.0])
    assert t_stat(x) == round(x.mean() / x.std(ddof=1) * sqrt(5), 3)
    assert t_stat([0.0, 0.0]) is None and t_stat([0.01]) is None


def test_summary_reports_costs_twice_cost_best_days_and_halves():
    n = 40
    gross = np.full(n, 0.002)
    gross[:BEST_DAYS] = 0.05  # the profit sits in ten days
    gross[BEST_DAYS:] = np.linspace(-0.004, 0.003, n - BEST_DAYS)
    cost = np.full(n, 0.0005)
    d = Daily.of(_days(n), gross, cost, np.ones(n, bool))
    s = summary(d)
    assert s["t"] == t_stat(gross - cost)
    assert s["double_cost_t"] == t_stat(gross - 2 * cost)
    assert s["best_days_removed_t"] < s["t"]
    assert s["t_before_2017"] == t_stat((gross - cost)[:31])
    assert set(s["return_by_year"]) == {"2016", "2017"}


def test_score_splits_train_and_validation():
    days = [date(2023, 11, 20) + timedelta(days=i) for i in range(12)]
    d = Daily.of(days, np.full(12, 0.001), np.zeros(12), np.ones(12, bool))
    out = score(d)
    assert out["train"]["sessions"] == 6 and out["validation"]["sessions"] == 6


def test_daily_rejects_unordered_or_ragged_input():
    with pytest.raises(ValueError):
        Daily.of([date(2020, 1, 2), date(2020, 1, 1)], [0, 0], [0, 0], [0, 0])
    with pytest.raises(ValueError):
        Daily.of([date(2020, 1, 1)], [0, 0], [0], [0])


def test_coin_share_and_verdict():
    assert coin_share(2.0, [1.0, 2.0, 3.0, -1.0]) == 0.5
    assert coin_share(2.0, []) is None
    assert coin_share(2.0, [None, 3.0]) == 0.5 and coin_share(None, [1.0]) is None
    assert verdict(None, 0.01) == "fail"
    assert verdict(2.8, 0.01) == "clears_screen"
    assert verdict(2.0, 0.01) == "near_miss"
    assert [verdict(t, 0.01) for t in (2.70, 2.69, 1.5, 1.49)] == [
        "clears_screen", "near_miss", "near_miss", "fail"]
    assert verdict(2.8, -0.01) == "fail"


def test_auction_positions_short_five_days_then_long_five():
    days = _days(15)
    pos = positions(days, [days[6]])
    assert list(pos) == [0, 0, -1, -1, -1, -1, -1, 1, 1, 1, 1, 1, 0, 0, 0]
