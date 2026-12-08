"""Planted-edge calibration of the research screen, on invented sessions (no licensed data)."""

from datetime import date

import pytest

from algua.futures import continuation_real, idea_ledger, screen, screen_calibration
from algua.futures.synthetic_sessions import synthetic_sessions


@pytest.fixture
def sessions(tmp_path, monkeypatch):
    monkeypatch.setenv("ALGUA_FUTURES_IDEA_DIR", str(tmp_path))
    train = synthetic_sessions(30, date(2023, 9, 1))
    valid = synthetic_sessions(10, date(2024, 1, 2))
    days = {**train, **valid}
    monkeypatch.setattr(continuation_real, "load_sessions", lambda store, split=None: (days, {}))
    return days


def _decide(f, q, sessions):
    rule = screen_calibration.oracle(f, q, 1)
    return [rule(bars, None, screen_calibration.BRACKET) for bars in sessions.values()]


def test_oracle_trades_share_f_and_q_controls_the_side(sessions):
    assert not any(_decide(0.0, 1.0, sessions))
    every = _decide(1.0, 1.0, sessions)
    assert all(len(c) == 1 and 30 <= c[0].index < 240 for c in every)
    worst = _decide(1.0, 0.0, sessions)
    assert all(a[0].side == -b[0].side for a, b in zip(every, worst, strict=True))


def test_run_stores_each_cell_once_and_summary_screens_it(sessions):
    out = screen_calibration.run(None, [1.0], [0.5, 1.0], [0, 1])
    assert out == {"scored": 4, "stored": 4}
    assert screen_calibration.run(None, [1.0], [0.5, 1.0], [0, 1])["scored"] == 0
    con = idea_ledger._db()
    assert idea_ledger.trial_count(con) == idea_ledger.PRIOR_TRIALS  # not research trials
    cells = screen_calibration.summary()["cells"]
    assert [(c["f"], c["q"], c["runs"]) for c in cells] == [(1.0, 0.5, 2), (1.0, 1.0, 2)]
    null, perfect = cells
    assert perfect["r_per_trade"] > null["r_per_trade"]
    assert set(perfect["check_pass_rate"]) == set(
        screen.evaluate(*_fake_parts(), idea_ledger.PRIOR_TRIALS))


def test_upper_bound_is_conservative():
    assert screen_calibration._upper95(0, 300) == pytest.approx(0.01, abs=0.001)
    assert screen_calibration._upper95(5, 5) == 1.0


def _fake_parts():
    part = {"net_usd": 1.0, "daily_t_stat": 1.0, "excess_over_control_usd": 1.0,
            "plateau": True, "robustness": "pass"}
    return {"train": part, "validation": part}, {}
