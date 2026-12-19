"""The fix menu, the funnel's decisions and the fake ideas, on invented data."""

from dataclasses import replace
from datetime import date, timedelta

import numpy as np
import pytest

from algua.funnel import attacks, fakes, fixes, steps
from algua.funnel import panel as p
from algua.funnel import score as s
from algua.funnel.engine import Trade

ALL = (date(2015, 1, 1), date(2016, 1, 1))


@pytest.fixture(scope="module")
def scorer():
    return s.Scorer(p.synthetic(120))


def _rule(day, params):
    size = params["stop"]
    return [Trade(p.index(h), 1, size, 2 * size, m) for m in day.markets for h in (18, 8, 11, 14)]


def _trades(scorer, *names, signal=None, params=None):
    rule = fixes.refine(_rule, names, signal)
    return rule(scorer.day(60, ("GC", "HG")), params or {"stop": 30})


@pytest.mark.parametrize("name, hours", [
    ("only_night", [18]), ("not_night", [8, 11, 14]), ("only_midday", [11]),
    ("not_afternoon", [18, 8, 11]), ("first_trade_only", [18])])
def test_fixes_that_trade_less(scorer, name, hours):
    got = _trades(scorer, name)
    assert [(t.market, t.index) for t in got] == [
        (m, p.index(h)) for m in ("GC", "HG") for h in hours]


def test_fixes_stack_in_order(scorer):
    assert [t.index for t in _trades(scorer, "not_night", "first_trade_only")] == [p.index(8)] * 2
    assert _trades(scorer, "first_trade_only", "not_night") == []


def test_fixes_that_change_the_exit(scorer):
    base = _trades(scorer)
    assert {t.stop for t in _trades(scorer, "stop_tighter", "stop_tighter")} == {13}
    assert {t.target for t in _trades(scorer, "target_farther")} == {90}
    got = _trades(scorer, "leave_after_3h", "leave_after_1h")
    assert [t.exit_index for t in got][:3] == [b.index + 60 for b in base][:3]
    assert got[3].exit_index is None  # 14:00 plus an hour is past the close


def test_calm_and_wild_days_split_the_trades(scorer):
    calm, wild = (scorer.score(fixes.refine(_rule, [f]), {"stop": 30}, ("GC", "HG"), *ALL)
                  for f in ("only_calm", "only_wild"))
    both = scorer.score(_rule, {"stop": 30}, ("GC", "HG"), *ALL)
    assert (calm.trades + wild.trades == both.trades).all()
    assert calm.trades.any() and wild.trades.any()
    assert not calm.trades[both.wild].any() and not wild.trades[~both.wild].any()


def test_calm_and_wild_drop_a_trade_on_an_absent_market(scorer):
    day = scorer.day(60, ("GC", "HG"))
    assert day.markets == ("GC", "HG")
    day = replace(day, markets=("GC",), wild=s.Fixed({"GC": day.wild["GC"]}))
    trades = [Trade(900, 1, 30, 60, m) for m in ("GC", "HG")]
    got = [fixes.refine(lambda d, p: trades, [f])(day, {}) for f in ("only_calm", "only_wild")]
    assert sorted(got, key=len) == [[], trades[:1]]


def test_wild_uses_earlier_sessions_only(scorer):
    day = scorer.day(60, ("GC",))
    before = day.history["GC"]
    ranges = before[:, 1] - before[:, 2]
    assert day.wild["GC"] == (ranges[-20:].mean() > np.median(ranges))


def test_a_stronger_signal_moves_the_threshold_the_right_way():
    names = ["signal_stronger", "signal_much_stronger"]
    assert fixes.stronger({"gap": 100}, ("gap", 1), names) == {"gap": 188}
    assert fixes.stronger({"gap": 100}, ("gap", -1), names) == {"gap": 53}


def test_only_the_menu_is_accepted(scorer):
    with pytest.raises(ValueError, match="menu"):
        _trades(scorer, "double_the_size")
    with pytest.raises(ValueError, match="fit"):
        _trades(scorer, "signal_stronger")


def _unbeaten(on):
    """Attacks that fail nothing: every coin run loses, and late entries still profit."""
    return attacks.Attacked(np.full(10, -1e9), dict.fromkeys((attacks.DELAY, *attacks.SHOWN), 1.0))


def _score(daily, cost=0.0, control=-1.0, wild=None):
    """A made-up score on consecutive days from the first training day; one row per market."""
    daily = np.atleast_2d(np.asarray(daily, float))
    n = daily.shape[1]
    days = tuple(steps.TRAIN_START + timedelta(days=i) for i in range(n))
    if wild is None:
        wild = np.tile(np.arange(n) % 2 == 0, (len(daily), 1))
    return s.Score(tuple("ABCDEFGH"[: len(daily)]), days, daily, daily + cost,
                   np.full(daily.shape, control / n), np.ones(daily.shape, dtype=int), wild, ())


def _noise(mean, n=4800, seed=1):
    """Random days with exactly this mean and a standard deviation of 1."""
    x = np.random.default_rng(seed).normal(size=n)
    return (x - x.mean()) / x.std(ddof=1) + mean


def test_first_test_is_before_costs_and_never_sees_the_late_years():
    early = int((steps.EARLY[1] - steps.EARLY[0]).days)
    daily = np.concatenate([_noise(0.0, early), np.full(1500, -5.0)])
    assert not steps.first_test(_score(daily, cost=0.01))["passed"]
    assert steps.first_test(_score(daily, cost=0.03))["passed"]  # t 1.7 before costs
    beaten = steps.first_test(_score(daily, cost=0.03, control=1000.0))
    assert beaten["checks"]["beats_random_timing"] is False and not beaten["passed"]


def test_a_fix_must_help_in_both_periods():
    early = int((steps.EARLY[1] - steps.EARLY[0]).days)
    late = np.arange(4800) >= early
    base = _noise(0.0)
    both = steps.judge_fix(_score(base), _score(base + 0.02))
    assert both.kept and both.early_t > 0
    only_early = steps.judge_fix(_score(base), _score(base + 0.02 * ~late - 0.02 * late))
    assert only_early.early and not only_early.late and not only_early.kept
    idle = replace(_score(base + 0.02), trades=np.zeros((1, 4800), dtype=int))
    assert not steps.judge_fix(_score(base), idle).kept


def test_screen_needs_the_bar_and_every_check():
    good = _score(_noise(0.05))  # t 3.5
    assert steps.screen(good, lambda: [good, good], _unbeaten)["passed"]
    low = steps.screen(_score(_noise(0.03)), lambda: pytest.fail("not needed below the bar"),
                       lambda on: pytest.fail("not needed below the bar"))
    assert low["checks"] == {"t_at_bar": False} and not low["passed"]
    bad = _score(_noise(-0.05))
    got = steps.screen(good, lambda: [good, bad, bad], _unbeaten)
    assert got["checks"]["nearby_settings_profit"] is False
    lucky = _noise(-0.01)
    lucky[30:110] = 5.0  # all of it inside the third quarter of 2010
    lucky = _score(lucky)
    got = steps.screen(lucky, lambda: [], _unbeaten)
    assert got["checks"]["no_single_quarter"] is False
    assert steps.BAR == 2.70  # the owner's floor
    with pytest.raises(ValueError, match="never goes below"):
        steps.screen(good, lambda: [], _unbeaten, bar=2.65)


def test_a_link_idea_is_refined_on_early_years_and_proven_on_late_ones():
    worse_late = np.concatenate([_noise(0.1, 2400), _noise(-0.1, 2400, seed=2)])
    flat = _score(_noise(0.0))
    assert not steps.judge_fix(flat, _score(worse_late)).kept
    assert steps.judge_fix(flat, _score(worse_late), link=True).kept
    good = _score(_noise(0.1))
    late = steps.t_stat(good.total()[steps.inside(good, steps.LATE)])
    for bar, ok in ((late - 0.1, True), (late + 0.1, False)):
        got = steps.screen(good, lambda: [], _unbeaten, link_bar=bar)
        assert got["checks"]["link_holds_later"] == ok and got["late_t"] == late
    assert "late_t" not in steps.screen(good, lambda: [], _unbeaten)


def test_screen_wants_calm_and_wild_unless_the_idea_names_one():
    n = 4800
    wild = np.arange(n) % 2 == 0
    score = _score(_noise(0.0) + np.where(wild, 0.15, -0.03), wild=wild[None, :])
    assert steps.screen(score, lambda: [], _unbeaten)["checks"]["calm_profit"] is False
    assert steps.screen(score, lambda: [], _unbeaten, regime="wild")["passed"]
    assert not steps.screen(score, lambda: [], _unbeaten, regime="calm")["passed"]


def test_a_group_must_not_live_on_one_market():
    one = np.stack([_noise(0.10), _noise(-0.01, seed=2)])
    got = steps.screen(_score(one), lambda: [], _unbeaten)
    assert got["checks"]["profit_without_best_market"] is False


def test_loss_report_adds_up_and_stays_in_the_early_years(scorer):
    got = scorer.score(_rule, {"stop": 30}, ("GC", "HG"), *ALL)
    report = steps.losses(got, scorer)
    filled = sum(f.entry_minute is not None for _, _, f in got.fills)
    for parts in report.values():
        assert sum(x["trades"] for x in parts.values()) == filled
        assert sum(x["net_r"] for x in parts.values()) == pytest.approx(got.daily.sum(), abs=0.1)
    late = replace(got, days=tuple(d.replace(year=2020) for d in got.days))
    assert not any(steps.losses(late, scorer).values())


def test_worthless_means_worthless(scorer):
    """Over many coins the average trade earns nothing, with or without a fix."""
    for names in ([], ["only_open"], ["stop_tighter"]):
        x = []
        for seed in range(40):
            fake = fakes.Fake(seed, 1.0, ("SP", "CL"), (25, 50), fakes.DAY, None)
            rule = fixes.refine(fake.rule, names, fakes.SIGNAL)
            got = scorer.score(rule, fake.params, fake.markets, *ALL)
            fair = fakes.worthless(scorer, got)
            x += [a for a in fair.daily.ravel() if a]
            assert np.allclose(fair.gross - fair.daily, got.gross - got.daily)
        assert len(x) > 1000 and abs(np.mean(x)) < 3 * np.std(x) / len(x) ** 0.5


def test_fake_run_is_repeatable_and_screens_after_every_round(tmp_path, monkeypatch):
    short = s.Scorer(p.synthetic(120, date(2018, 9, 3)))  # early and late years both
    monkeypatch.setattr(fakes, "first_test", lambda score: {"passed": True})
    fake = fakes.Fake.draw(5, 1.0, True, 0.1)
    got = fakes.run(short, fake)
    assert got == fakes.run(short, fake)
    assert len(got["screens"]) == fakes.ROUNDS + 1 and len(got["fixes"]) <= fakes.ROUNDS


def test_table_counts_every_idea_that_started():
    def row(passed):
        return {"seed": 0, "edge": 0.0, "often": 0.1, "group": False, "first_test": passed,
                "fixes": [["only_calm", True]] if passed else [],
                "screens": [{"passed": False}] * 3 + [{"passed": True}] if passed else []}
    got = fakes.table([row(True)] + [row(False)] * 99)
    assert got[0]["screen"] == [0, 0, 0, 0.01] and got[0]["ideas"] == 100
    assert got[0]["screen_upper95"][3] == pytest.approx(0.0466, abs=1e-3)


def test_fake_ideas_can_enter_with_market_and_stop_orders(scorer, monkeypatch):
    limit, stop = fakes.cells(2, 0), fakes.cells(2, 0, "stop")
    assert [f.seed for f in limit][:2] == [0, 1]  # the preregistered run's seeds, unchanged
    assert {f.entry for f in limit} == {"limit"} and limit[0] == fakes.Fake.draw(0, 0.1, False)
    seeds = {f.seed for f in limit} | {f.seed for f in fakes.cells(2, 0, "market")}
    assert not seeds & {f.seed for f in stop}
    assert stop[0] == replace(fakes.Fake.draw(stop[0].seed, 0.1, False), entry="stop")
    fake = replace(fakes.Fake(1, 1.0, ("SP", "CL"), (25, 50), fakes.DAY, None), entry="stop")
    assert fake.params["beyond"] == fakes.BEYOND
    got = scorer.score(fake.rule, fake.params, fake.markets, *ALL)
    assert got.fills and all(t.entry == "stop" and t.offset for _, t, _ in got.fills)
    monkeypatch.setattr(fakes, "first_test", lambda score: {"passed": True})
    row = fakes.run(scorer, fake, rounds=0)
    assert row["entry"] == "stop" and len(row["screens"]) == 1 and not row["fixes"]
    table = fakes.table([row, {**row, "seed": 2}])
    assert table[0]["entry"] == "stop" and len(table[0]["screen"]) == 1
    assert fakes.worker(fakes.ROUNDS) is fakes._work


def test_table_keeps_a_cell_in_which_nothing_passed_the_first_test():
    def row(rounds=None):
        r = {"seed": 0, "edge": 0.0, "often": 0.1, "group": False, "first_test": False,
             "fixes": [], "screens": []}
        return r if rounds is None else r | {"rounds": rounds}

    assert fakes.table([row()] * 10)[0]["screen"] == [0.0] * 4
    assert fakes.table([row(0)] * 10)[0]["screen_upper95"] == [pytest.approx(0.2589, abs=1e-3)]
    mixed = [row(0) | {"first_test": True, "screens": [{"passed": False}]},
             row(3) | {"first_test": True, "screens": [{"passed": False}] * 4}]
    with pytest.raises(ValueError, match="rounds"):
        fakes.table(mixed)


def test_a_fix_never_takes_a_trade_under_2r():
    """A wider stop or a nearer target stops at 2R (owner's 2R rule, 2026-12-17)."""
    from algua.funnel.fixes import MENU

    trade = Trade(900, 1, 30, 60, "GC")
    assert MENU["stop_wider"](trade, None).stop == 30
    assert MENU["target_nearer"](trade, None).target == 60
    assert MENU["stop_tighter"](trade, None).stop == 20
    assert MENU["stop_wider"](Trade(900, 1, 30, 120, "GC"), None).stop == 45
    assert MENU["target_nearer"](Trade(900, 1, 30, 120, "GC"), None).target == 80
    assert MENU["target_nearer"](Trade(900, 1, 30, 80, "GC"), None).target == 60  # not 53


@pytest.mark.parametrize("fix", ["stop_tighter", "target_farther", "stop_wider"])
def test_a_fix_never_hides_a_rule_trade_under_2r(scorer, fix):
    from algua.funnel.fixes import refine

    rule = refine(lambda day, p: [Trade(900, 1, 30, 59, m) for m in day.markets], [fix])
    with pytest.raises(s.UnderTwoR):
        scorer.score(rule, {}, ("GC",), *steps.TRAINING)


@pytest.mark.parametrize(("payoff", "ok"), [(None, True), (2.0, True), (1.999, False)])
def test_the_screen_needs_an_average_win_twice_the_average_loss(scorer, monkeypatch, payoff, ok):
    got = scorer.score(lambda day, p: [Trade(900, 1, 30, 60, m) for m in day.markets], {},
                       ("GC",), *steps.TRAINING)
    monkeypatch.setattr(steps, "t_stat", lambda daily: 9.0)
    monkeypatch.setattr(steps, "shape", lambda s, on: {"per_trade": {"payoff": payoff}})
    assert steps.screen(got, lambda: [], _unbeaten)["checks"]["payoff_at_least_2r"] is ok


def test_control_ideas_always_trade_2r(scorer):
    """Fake ideas go through the same 2R check as real ones, after rounding on every day."""
    from algua.funnel.fakes import Fake

    for seed in range(12):
        fake = Fake.draw(seed, 1.0, group=bool(seed % 2))
        for i in range(0, len(scorer.panel.days), 5):
            for trade in fake.rule(scorer.day(i, fake.markets), fake.params):
                assert trade.target >= 2 * trade.stop


def _hit(coin=-1e9, late=1.0):
    return lambda on: attacks.Attacked(np.full(1000, coin),
                                       {attacks.DELAY: late, **dict.fromkeys(attacks.SHOWN, -5.0)})


def test_the_screen_kills_an_idea_a_coin_for_its_side_matches():
    good = _score(_noise(0.05))  # net 240 R
    assert steps.screen(good, lambda: [], _hit(coin=239.0))["passed"]
    got = steps.screen(good, lambda: [], _hit(coin=240.0))
    assert got["checks"]["beats_coin_flip_direction"] is False and not got["passed"]
    assert got["coin_flip_p95_r"] == 240.0
    runs = np.arange(1000.0)  # the 95th percentile of the runs, not their best
    got = steps.screen(good, lambda: [], lambda on: attacks.Attacked(runs, _hit()(on).late))
    assert got["coin_flip_p95_r"] == pytest.approx(949.05)
    assert got["checks"]["beats_coin_flip_direction"] is False


def test_the_screen_kills_an_idea_a_minute_late_erases():
    good = _score(_noise(0.05))
    passed = steps.screen(good, lambda: [], _hit(late=0.5))
    assert passed["passed"]  # 5 and 15 minutes late are shown, never decide
    assert (passed["late_1_r"], passed["late_5_r"], passed["late_15_r"]) == (0.5, -5.0, -5.0)
    got = steps.screen(good, lambda: [], _hit(late=0.0))
    assert got["checks"]["late_entry_profit"] is False and not got["passed"]


def test_the_screen_kills_an_idea_double_costs_erase():
    daily = _noise(0.05)  # 240 R over 4800 days and trades
    ok = steps.screen(_score(daily, cost=0.04), lambda: [], _unbeaten)  # costs 192 R
    assert ok["passed"] and ok["double_cost_r"] == pytest.approx(48.0)
    got = steps.screen(_score(daily, cost=0.06), lambda: [], _unbeaten)
    assert got["double_cost_r"] == pytest.approx(-48.0)
    assert got["checks"]["double_cost_profit"] is False and not got["passed"]


def test_the_screen_kills_an_idea_whose_trades_cost_over_a_tenth_of_r():
    daily = _noise(0.05)
    ok = steps.screen(_score(daily, cost=0.04), lambda: [], _unbeaten)
    assert ok["cost_per_trade_r"] == pytest.approx(0.04)
    few = _score(daily, cost=0.04)
    few = replace(few, trades=(np.arange(4800) % 4 == 0).astype(int)[None, :])  # 1200 trades
    got = steps.screen(few, lambda: [], _unbeaten)
    assert got["cost_per_trade_r"] == pytest.approx(0.16) and got["checks"]["double_cost_profit"]
    assert got["checks"]["cost_per_trade_under_0_1r"] is False and not got["passed"]


def test_cost_numbers_show_below_the_bar_too():
    low = steps.screen(_score(_noise(0.0), cost=0.01), lambda: [],
                       lambda on: pytest.fail("not needed below the bar"))
    assert low["checks"] == {"t_at_bar": False}
    assert low["cost_per_trade_r"] == pytest.approx(0.01)
    assert low["double_cost_r"] == pytest.approx(-48.0)
    assert "coin_flip_p95_r" not in low and "late_1_r" not in low


def test_fake_ideas_meet_the_same_attacks(scorer):
    """A worthless trade's other side is its result turned over; late, it stays worthless."""
    fake = fakes.Fake(3, 1.0, ("SP", "CL"), (25, 50), fakes.DAY, None)
    raw = scorer.score(fake.rule, fake.params, fake.markets, *ALL)
    got = fakes.worthless(scorer, raw)
    on = np.ones(len(got.days), dtype=bool)
    hit = fakes.attacks(scorer, got)(on)
    assert len(hit.coin) == attacks.DRAWS and abs(np.median(hit.coin)) < 3 * hit.coin.std()
    assert hit.late[attacks.DELAY] == pytest.approx(
        fakes.worthless(scorer, attacks.delayed(scorer, raw, attacks.DELAY, on)).total().sum())


def test_an_idea_without_a_filled_trade_has_no_cost_per_trade():
    idle = replace(_score(_noise(0.05)), trades=np.zeros((1, 4800), dtype=int))
    got = steps.screen(idle, lambda: [], _unbeaten)
    assert got["cost_per_trade_r"] is None and got["checks"]["cost_per_trade_under_0_1r"]
