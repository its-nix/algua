"""Equal-risk units, the v3 checks and the planted-edge bank, on invented sessions."""

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import numpy as np
import pytest

from algua.futures import screen_v3 as v3
from algua.futures import screen_v3_calibration as cal
from algua.futures.price_partitions import PartitionDates
from algua.futures.simulator import Fill
from algua.futures.synthetic_sessions import synthetic_sessions

DAYS = [date(2012, 1, 2) + timedelta(days=i) for i in range(1600)]
CALENDAR = v3.Calendar.of(DAYS, [50 + i % 7 for i in range(1600)])


def _judge(daily, control=-1.0, **kw):
    daily = np.asarray(daily, dtype=float)
    k = len(daily)
    return v3.judge(daily, np.full(k, control), np.full(k, 500), CALENDAR, **kw)


def _good(rng, k=9, edge=0.1):
    return rng.normal(edge, 1, (k, len(DAYS)))


def test_adr_needs_twenty_prior_sessions_and_uses_the_last_twenty():
    assert v3.adr([100] * 19) is None
    assert v3.adr([999] * 5 + [100] * 20) == 100


def test_legacy_distances_scale_with_adr_and_have_a_floor():
    assert v3.from_legacy(40, 160) == 40
    assert v3.from_legacy(40, 320) == 80
    assert v3.from_legacy(40, 20) == v3.MIN_STOP


@pytest.mark.parametrize("outcome, exit_ticks, slip", [("target", 5040, 0), ("stop", 4959, 1),
                                                       ("force_flat", 5009, 1)])
def test_costs_are_restated_at_the_reference_level(outcome, exit_ticks, slip):
    def episode(level):
        shift = level - 5000
        return SimpleNamespace(
            entry=Fill(None, level), outcome=outcome, fees=Decimal("1.20"),
            net_dollars=(exit_ticks + shift - level) * Decimal("1.25") - Decimal("1.20"))

    clean = (exit_ticks + slip - 5000) / 40  # R before fees and slippage
    actual = (1.20 + slip * 1.25) / 50
    assert v3.net_r(episode(5000), 40) == pytest.approx(clean - actual * 5000 / v3.COST_LEVEL)
    assert v3.net_r(episode(30000), 40) == pytest.approx(clean - actual)  # never above actual
    assert v3.net_r(SimpleNamespace(entry=None), 40) == 0


def test_settings_are_the_base_and_two_steps_of_the_first_four_parameters():
    grid = v3.settings({"a": 30, "b": 60, "c": 90, "d": 120, "e": 5})
    assert len(grid) == 9
    assert grid[0] == {"a": 30, "b": 60, "c": 90, "d": 120, "e": 5}
    assert [g["a"] for g in grid[1:3]] == [20, 45]
    assert all(g["e"] == 5 for g in grid)


def test_the_best_setting_is_kept_and_a_real_edge_passes():
    daily = _good(np.random.default_rng(1))
    daily[4] += 0.1
    best, t, checks = _judge(daily)
    assert best == 4 and t == pytest.approx(v3.t_stats(daily)[4])
    assert all(checks.values())


def test_a_lone_spike_fails_because_the_other_settings_lose():
    daily = _good(np.random.default_rng(2), edge=-0.1)
    daily[0] += 0.3
    best, _, checks = _judge(daily)
    assert best == 0 and not checks["others_positive"]


def test_one_quarter_or_one_volatility_half_cannot_carry_the_profit():
    rng = np.random.default_rng(3)
    burst = rng.normal(0, 0.1, (1, len(DAYS)))
    burst[0] -= burst[0].mean() + 0.001
    burst[0, :60] += 2
    assert not _judge(burst)[2]["no_single_quarter"]
    split = np.where(CALENDAR.volatile, 0.5, -0.1)[None] + rng.normal(0, 0.1, (1, len(DAYS)))
    assert not _judge(split)[2]["calm_and_volatile"]
    assert _judge(split, regime="volatile")[2]["calm_and_volatile"]
    assert not _judge(split, regime="calm")[2]["calm_and_volatile"]


def test_settings_with_too_few_trades_are_never_kept():
    daily = _good(np.random.default_rng(4), k=2)
    daily[1] += 1
    best, _, _ = v3.judge(daily, np.full(2, -1.0), np.array([40, 39]), CALENDAR)
    assert best == 0
    assert v3.judge(daily, np.full(2, -1.0), np.array([3, 3]), CALENDAR)[2] == {"active": False}


def test_the_exam_needs_positive_sealed_results_and_a_combined_t_of_three():
    rng = np.random.default_rng(5)
    past, sealed = rng.normal(0.08, 1, 3400), rng.normal(0.08, 1, 500)
    got = v3.exam((3400, past.sum(), (past**2).sum()), sealed)
    assert got["combined_t"] == pytest.approx(v3.t_stats(np.concatenate([past, sealed])))
    assert got["passed"]
    assert not v3.exam((3400, past.sum(), (past**2).sum()), sealed - sealed.mean() - 0.01)["passed"]
    assert not v3.exam((3400, 1.0, (past**2).sum()), sealed)["passed"]


def test_without_best_days_removes_five_percent_of_active_sessions():
    daily = np.array([0.0] * 100 + [1.0] * 19 + [10.0])
    assert v3.without_best_days(daily) == 19


@pytest.fixture(scope="module")
def bank():
    sessions = {**synthetic_sessions(45, date(2023, 8, 1)),
                **synthetic_sessions(6, date(2024, 1, 2))}
    split = PartitionDates(date(2010, 6, 6), date(2023, 11, 26), date(2024, 11, 26),
                           date(2026, 11, 26))
    return cal.build_bank(sessions, split)


def test_bank_skips_the_warm_up_and_round_trips(bank, tmp_path):
    assert len(bank.days) == 31 and bank.train.sum() == 25
    assert bank.r.shape == (31, 14, 2, 3, 5)
    assert (bank.train[bank.peer] == bank.train).all()
    assert (bank.r[~bank.filled] == 0).all() and bank.filled.mean() > 0.5
    bank.save(tmp_path / "bank.npz")
    again = cal.Bank.load(tmp_path / "bank.npz")
    assert again.days == bank.days and (again.r == bank.r).all()


def test_bank_refuses_sealed_sessions():
    sessions = synthetic_sessions(22, date(2024, 12, 2))
    split = PartitionDates(date(2010, 6, 6), date(2023, 11, 26), date(2024, 11, 26),
                           date(2026, 11, 26))
    with pytest.raises(ValueError, match="train and validation"):
        cal.build_bank(sessions, split)


def test_the_null_leaves_no_exit_with_an_edge(bank):
    for name in cal.PAYOFFS:
        pay = cal.Payoff(bank, name)
        q = pay.q(0.0, slice(None))
        edges = q * pay.better + (1 - q) * pay.worse
        assert edges.max() == pytest.approx(0, abs=1e-9)
        q = pay.q(0.1)
        assert q * pay.better[0] + (1 - q) * pay.worse[0] == pytest.approx(0.1)


def test_fake_ideas_follow_their_planted_edge_and_every_cell_is_reported(bank, monkeypatch):
    pay, calendar = cal.Payoff(bank, "even"), v3.Calendar.of(
        [d for d, t in zip(bank.days, bank.train, strict=True) if t], bank.adr[bank.train])
    monkeypatch.setattr(v3, "MIN_TRADES", 1)
    high = [cal.fake_idea(pay, bank, calendar, 1.0, 1.0, 0.6, np.random.default_rng(s))[0]
            for s in range(20)]
    low = [cal.fake_idea(pay, bank, calendar, 1.0, 0.0, 0.6, np.random.default_rng(s))[0]
           for s in range(20)]
    assert min(high) > max(low)
    monkeypatch.setattr(cal, "EDGES", (0.05,))
    out = cal.calibrate(bank, null_runs=3, power_runs=2)
    assert len(out["cells"]) == 3 * 3 * 3 * 2
    assert out["t_star"] is None  # three runs can never bound a false-pass rate at 2%
