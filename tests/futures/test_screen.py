"""Research screen versions (no licensed data)."""

from datetime import date, timedelta

import pytest

from algua.futures import screen


def _days(values, start=date(2015, 1, 1)):
    return {(start + timedelta(days=7 * i)).isoformat(): v for i, v in enumerate(values)}


def test_active_deletion_does_not_punish_sparsity():
    # 200 weekly sessions, 20 active: a steady edge on few days survives losing its best day.
    values = [0] * 200
    for i in range(0, 200, 10):
        values[i] = 300 if (i // 10) % 3 else -200
    daily = _days(values)
    assert screen.deletion_active(daily)
    # Removing the best 5% of ALL sessions (10 days) would take every winner but three.
    assert sum(sorted(values, reverse=True)[10:]) < 0


def test_active_deletion_rejects_one_day_wonders():
    values = [0] * 200
    values[50], values[120] = 100_000, -500
    assert not screen.deletion_active(_days(values))


def test_v2_needs_calibrated_t_and_ignores_validation(monkeypatch):
    part = {"net_usd": 10.0, "daily_t_stat": 2.5, "excess_over_control_usd": 1.0,
            "plateau": True}
    daily = {"train": _days([0, 300, 0, 200, -100] * 40)}
    parts = {"train": part, "validation": {"net_usd": -50.0}}
    monkeypatch.setattr(screen, "V2_T_MIN", None)
    with pytest.raises(ValueError):
        screen.evaluate(parts, daily, 1000, "v2")
    monkeypatch.setattr(screen, "V2_T_MIN", 2.4)
    assert all(screen.evaluate(parts, daily, 1000, "v2").values())
    monkeypatch.setattr(screen, "V2_T_MIN", 2.6)
    assert not screen.evaluate(parts, daily, 1000, "v2")["train_t_at_bar"]


def test_current_screen_is_calibrated():
    # v2 is adopted only with its preregistered T* (screen-v2 preregistration, Result 2).
    assert screen.CURRENT in screen.SCREENS
    if screen.CURRENT == "v2":
        assert screen.V2_T_MIN == screen.current_t_bar(10_000) == 2.8
