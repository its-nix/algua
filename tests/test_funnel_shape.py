"""The reporting fields beside each test and screen: they show, they never decide."""

from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from algua.funnel import attacks, steps
from algua.funnel import panel as p
from algua.funnel import score as s
from algua.funnel.engine import Fill, Trade
from algua.funnel.shape import shape

ALL = (date(2015, 1, 1), date(2016, 1, 1))
NEW = ("per_trade", "path")
# funnel-4 (2026-12-19): reported beside every screen, and past the bar the attacks' numbers.
FUNNEL_4 = ("double_cost_r", "cost_per_trade_r", "coin_flip_p95_r", "late_1_r", "late_5_r",
            "late_15_r")
ATTACK_CHECKS = ("beats_coin_flip_direction", "late_entry_profit", "double_cost_profit",
                 "cost_per_trade_under_0_1r")


def _rule(day, params):
    size = params["stop"]
    return [Trade(p.index(h), 1 if h % 2 else -1, size, 2 * size, m)
            for m in day.markets for h in (18, 8, 11, 14)]


@pytest.fixture(scope="module")
def scored():
    got = s.Scorer(p.synthetic(160)).score(_rule, {"stop": 30}, ("GC", "HG"), *ALL)
    on = got.trades > 0
    return got, replace(got, daily=got.daily + 0.8 * on, gross=got.gross + 0.8 * on)


def _old(result):
    out = {k: v for k, v in result.items() if k not in NEW + FUNNEL_4}
    if "checks" in out:
        out["checks"] = {k: v for k, v in out["checks"].items() if k not in ATTACK_CHECKS}
    return out


def _unbeaten(on):
    """Attacks that fail nothing: every coin run loses, and late entries still profit."""
    return attacks.Attacked(np.full(10, -1e9), dict.fromkeys((attacks.DELAY, *attacks.SHOWN), 1.0))


def test_verdicts_are_the_same_as_before_the_fields(scored):
    """Every key of these results, as main printed them before the fields came (2026-12-18)."""
    got, up = scored
    approx = pytest.approx
    assert _old(steps.first_test(got)) == {
        "passed": False, "checks": {"profit_before_costs": False, "trades_enough": True,
                                    "beats_random_timing": False},
        "gross_t": approx(-0.8900892805810051, rel=1e-12),
        "net_t": approx(-2.598780965049893, rel=1e-12),
        "net_r": approx(-65.4833362962963, rel=1e-12), "trades": 560}
    assert _old(steps.first_test(up)) == {
        "passed": True, "checks": {"profit_before_costs": True, "trades_enough": True,
                                   "beats_random_timing": True},
        "gross_t": approx(7.963267383378906, rel=1e-12),
        "net_t": approx(6.15301228805361, rel=1e-12),
        "net_r": approx(157.71666370370372, rel=1e-12), "trades": 560}
    assert _old(steps.screen(got, lambda: [got], _unbeaten)) == {
        "passed": False, "checks": {"t_at_bar": False}, "t": approx(-2.598780965049893, rel=1e-12),
        "net_r": approx(-65.4833362962963, rel=1e-12), "trades": 560,
        "double_cost_t": approx(-4.201411507331256, rel=1e-12),
        "without_best_days_r": approx(-90.47972740740741, rel=1e-12)}
    screened = steps.screen(up, lambda: [up, got], _unbeaten, link_bar=1.0)
    # funnel-3 (2026-12-19) adds the 2R check; the rest is as before. This idea aims at 2R, but
    # trades closed by time trim its wins to an average 1.24 times its average loss: it fails.
    assert screened["per_trade"]["payoff"] == pytest.approx(1.239)
    assert screened["checks"].pop("payoff_at_least_2r") is False
    assert _old(screened) == {
        "passed": False,
        "checks": {"t_at_bar": True, "trades_enough": True, "nearby_settings_profit": False,
                   "beats_random_timing": True, "no_single_quarter": True,
                   "three_of_four_blocks": True, "calm_profit": True, "wild_profit": True,
                   "profit_without_best_market": True, "link_holds_later": False},
        "t": approx(6.15301228805361, rel=1e-12), "net_r": approx(157.71666370370372, rel=1e-12),
        "trades": 560, "double_cost_t": approx(4.374456720237984, rel=1e-12),
        "without_best_days_r": approx(121.5202725925926, rel=1e-12), "late_t": float("-inf")}


def test_the_fields_sit_beside_every_test_and_screen(scored):
    got, _ = scored
    for result in (steps.first_test(got), steps.screen(got, lambda: [got], _unbeaten)):
        assert set(NEW) <= set(result)
        per = result["per_trade"]
        assert per["trades"] == result["trades"] == 560
        assert per["mean_r"] == pytest.approx(result["net_r"] / 560, abs=1e-3)
        assert per["payoff"] == pytest.approx(per["avg_win_r"] / per["avg_loss_r"], abs=2e-3)
        assert per["under_2r"] is (per["payoff"] < 2)


def _score(results, days):
    """A Score whose filled trades end on ``results`` R, before costs, on the given columns."""
    fills = tuple((col, Trade(10, 1, 10, 100, "GC"), Fill("time_exit", 20, 11, 1000, 19,
                                                          1000 + round(10 * r)))
                  for col, r in zip(days, results, strict=True))
    n = max(days) + 1
    daily = np.zeros((1, n))
    for col, r in zip(days, results, strict=True):
        daily[0, col] += r
    zero = np.zeros((1, n))
    return s.Score(("GC",), tuple(date(2015, 1, 1 + i) for i in range(n)), daily, zero, zero,
                   zero.astype(int), zero.astype(bool), fills)


def test_the_fields_on_trades_with_known_results(monkeypatch):
    monkeypatch.setattr("algua.funnel.shape.net_r", lambda t, f: (f.exit - f.entry) / 10)
    got = shape(_score([3.0, -1.0, -1.0, 2.0, -1.0, -1.0, -1.0], [0, 1, 1, 2, 3, 4, 5]),
                np.ones(6, bool))
    assert got["per_trade"] == {
        "trades": 7, "mean_r": 0.0, "detectable_r": round(2.70 * np.std(
            [3, -1, -1, 2, -1, -1, -1], ddof=1) / 7 ** 0.5, 3), "win_rate": 0.286,
        "avg_win_r": 2.5, "avg_loss_r": 1.0, "payoff": 2.5, "under_2r": False}
    assert got["path"] == {"worst_day_r": -2.0, "max_drawdown_r": 3.0,
                           "longest_losing_streak": 3}
    only_losses = shape(_score([-1.0], [0]), np.ones(1, bool))["per_trade"]
    assert (only_losses["payoff"], only_losses["under_2r"]) == (0.0, True)
    none = shape(_score([1.0], [0]), np.zeros(1, bool))
    assert none["per_trade"]["under_2r"] is None and none["path"]["worst_day_r"] is None
