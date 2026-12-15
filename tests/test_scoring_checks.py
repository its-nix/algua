"""The honesty checks and the weights book moved from the lab into the shared scorer."""

from datetime import date
from math import sqrt

import numpy as np
import pandas as pd
import pytest
from scipy.stats import norm

from algua.scoring import checks
from algua.scoring import weights as wt


def _index(n: int, start: str = "2022-11-01") -> pd.DatetimeIndex:
    return pd.date_range(start, periods=n, freq="B", tz="UTC", name="ts")


def test_alpha_recovers_a_planted_edge_and_is_zero_when_too_short():
    rng = np.random.default_rng(1)
    x = rng.normal(0, 0.01, 2000)
    y = 0.001 + 0.5 * x + rng.normal(0, 0.005, 2000)
    alpha, t = checks.hac_alpha(y, x)
    assert alpha == pytest.approx(0.001, abs=2e-4) and t > 5
    assert checks.hac_alpha(y[:29], x[:29]) == (0.0, 0.0)


def test_deflated_sharpe_falls_as_trials_grow():
    inputs = {"n": 1000, "sr": 0.05, "skew": 0.0, "kurt": 3.0}
    one = checks.deflated_sharpe(inputs, 1)
    assert one == round(float(norm.cdf(0.05 * sqrt(999) / sqrt(1 + 0.5 * 0.05**2))), 4)
    assert one > checks.deflated_sharpe(inputs, 10) > checks.deflated_sharpe(inputs, 1000)
    assert checks.deflated_sharpe({**inputs, "n": 20}, 1) == 0.0


def test_placebo_is_seeded_and_separates_timing_from_luck():
    rng = np.random.default_rng(2)
    fwd = rng.normal(0, 0.01, (400, 3))
    perfect = np.sign(fwd)
    observed = checks.sharpe((perfect * fwd).sum(axis=1))
    assert checks.placebo_p(perfect, fwd, observed, seed=7) == round(1 / 101, 4)
    noise = rng.choice([-1.0, 1.0], (400, 3))
    p = checks.placebo_p(noise, fwd, checks.sharpe((noise * fwd).sum(axis=1)), seed=7)
    assert p > 0.05 and p == checks.placebo_p(noise, fwd, checks.sharpe((noise * fwd).sum(axis=1)),
                                              seed=7)
    assert checks.placebo_p(perfect[:49], fwd[:49], observed, seed=7) == 1.0


def test_neighbours_and_plateau():
    assert checks.neighbours({"n": 2, "x": 1.0, "flag": True}) == [
        {"n": 1, "x": 1.0, "flag": True}, {"n": 3, "x": 1.0, "flag": True},
        {"n": 2, "x": 0.8, "flag": True}, {"n": 2, "x": 1.2, "flag": True}]
    assert checks.plateau([0.3, 0.2, 0.25, 0.4], 0.4)
    assert not checks.plateau([0.3, -0.1, 0.25, -0.4], 0.3)  # 2 of 4 positive
    assert not checks.plateau([0.1, 0.1, 0.1, 0.1], 0.4)  # median under half the base
    assert not checks.plateau([], 0.4)


def test_causal_catches_a_rule_that_reads_the_next_bar():
    close = pd.DataFrame({"A": np.linspace(100, 120, 300)}, index=_index(300))
    close["A"] += np.sin(np.arange(300))

    def past(c):
        return np.sign(c - c.shift(5))

    def peek(c):
        return np.sign(c.shift(-1) - c)

    cuts = (close.index[150], close.index[240])
    for rule, ok in ((past, True), (peek, False)):
        full = rule(close)
        assert checks.causal(lambda cut, r=rule: r(close[close.index < cut]), full, cuts) is ok


def test_book_charges_turnover_and_a_round_trip_into_each_roll():
    idx = _index(5)
    close = pd.DataFrame({"A": [100.0, 101.0, 102.0, 101.0, 103.0]}, index=idx)
    w = pd.DataFrame({"A": [1.0, 1.0, -1.0, -1.0, 0.0]}, index=idx)
    roll = pd.DataFrame({"A": [False, False, True, False, False]}, index=idx)
    b = wt.book(w, close, cost_bps=10.0, roll=roll)
    assert list(b.gross.index) == list(idx[:4])  # the last session earns nothing
    assert b.gross.iloc[0] == pytest.approx(0.01)
    # day 0: open 1 (10 bp); day 1: held into the day-2 roll (20 bp); day 2: flip 2 (20 bp)
    assert list(b.cost.round(6)) == [0.001, 0.002, 0.002, 0.0]
    assert list(b.net(2.0)) == list(b.gross - 2 * b.cost)
    d = b.daily()
    assert d.days == tuple(i.date() for i in idx[1:])  # relabelled by the session earned in


def test_the_session_straddling_validation_start_is_in_neither_window():
    idx = _index(6, "2022-11-28")  # Mon 28 .. Mon 5 Dec
    close = pd.DataFrame({"A": np.arange(100.0, 106.0)}, index=idx)
    b = wt.book(pd.DataFrame({"A": 1.0}, index=idx), close, 0.0)
    start = date(2022, 12, 1)
    train, val = b.train(start), b.validation(start)
    assert [i.day for i in b.gross.index[train]] == [28, 29]
    assert [i.day for i in b.gross.index[val]] == [1, 2]
    assert not (train | val).iloc[2]  # decided on 30 Nov, earned on 1 Dec


def test_clean_caps_gross_at_one_and_drops_untradable_markets():
    idx = _index(30)
    close = pd.DataFrame({"A": 100.0, "B": 50.0}, index=idx)
    volume = pd.DataFrame({"A": 10.0, "B": 0.0}, index=idx)
    raw = pd.DataFrame({"A": 3.0, "B": 1.0}, index=idx)
    w = wt.clean(raw, close, close * volume, min_dollar_volume=100.0)
    assert (w.iloc[:4] == 0).all().all()  # fewer than 5 sessions of volume history
    assert (w["A"].iloc[4:] == 1.0).all() and (w["B"] == 0).all()
