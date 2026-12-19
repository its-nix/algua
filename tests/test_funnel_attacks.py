"""The screen's attacks on an idea's own trades: a coin for their side, and a later decision."""

from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from algua.funnel import attacks, steps
from algua.funnel import panel as p
from algua.funnel.engine import Trade, net_r
from algua.funnel.score import Scorer

ALL = (date(2015, 1, 1), date(2016, 1, 1))
AT = p.index(10)
SIZE = 4  # ticks; small, so that one minute changes how a trade ends


@pytest.fixture(scope="module")
def scorer():
    return Scorer(p.synthetic(160))


def _won(scorer, i, at, side, size=SIZE):
    trade = Trade(at, side, size, 2 * size, "GC")
    return net_r(trade, scorer.replay(i, trade))


def _knowing(scorer, now_only=False, size=SIZE):
    """A rule that knows which side does better at ``AT``; ``now_only``: only on days when that
    side wins at ``AT`` and loses a minute later, so the edge lives in that one minute."""
    row = {d: i for i, d in enumerate(scorer.panel.days)}

    def rule(day, params):
        i = row[day.date]
        side = 1 if _won(scorer, i, AT, 1, size) >= _won(scorer, i, AT, -1, size) else -1
        if now_only and not _won(scorer, i, AT, side) > 0 > _won(scorer, i, AT + 1, side):
            return []
        return [Trade(AT, side, size, 2 * size, "GC")]

    return rule


def _all(got):
    return np.ones(len(got.days), dtype=bool)


def _attacked(scorer, rule):
    got = scorer.score(rule, {}, ("GC",), *ALL)
    on = np.ones(len(got.days), dtype=bool)
    return got, attacks.attack(scorer, got, on)


def test_coin_runs_are_fixed_and_fair():
    same, other = np.array([1.0, -1.0, 2.0]), np.array([-1.0, 1.0, -2.0])
    runs = attacks.coin_runs(same, other)
    assert len(runs) == attacks.DRAWS and (runs == attacks.coin_runs(same, other)).all()
    assert set(np.round(runs, 9)) <= {-4.0, -2.0, 0.0, 2.0, 4.0}
    assert abs(runs.mean()) < 0.2  # each side half the time
    assert (attacks.coin_runs(same, same) == 2.0).all()  # a side that does not matter


def test_the_other_side_is_the_same_trade_turned_over(scorer):
    got = scorer.score(lambda d, q: [Trade(AT, 1, 30, 60, m) for m in d.markets], {}, ("GC",),
                       *ALL)
    on = np.ones(len(got.days), dtype=bool)
    same, other = attacks.sides(scorer, got, on)
    assert len(same) == len(got.fills) and same.sum() == pytest.approx(got.total().sum())
    col, trade, _ = got.fills[3]
    row = scorer.panel.days.index(got.days[col])
    short = replace(trade, side=-1)
    assert other[3] == net_r(short, scorer.replay(row, short))
    later = np.arange(len(got.days)) >= 100  # the window decides which trades count
    assert len(attacks.sides(scorer, got, later)[0]) == sum(c >= 100 for c, _, _ in got.fills)


def test_no_delay_reproduces_the_score(scorer):
    rule = lambda d, q: [Trade(p.index(h), 1, 30, 60, m) for m in d.markets for h in (8, 10, 11)]  # noqa: E731
    got = scorer.score(rule, {}, ("GC", "HG"), *ALL)
    same = attacks.delayed(scorer, got, 0, _all(got))
    assert np.allclose(same.daily, got.daily) and (same.trades == got.trades).all()
    late = attacks.delayed(scorer, got, 5, _all(got))
    assert {t.index for _, t, _ in late.fills} == {p.index(h) + 5 for h in (8, 10, 11)}
    assert {(t.stop, t.target) for _, t, _ in late.fills} == {(30, 60)}
    window = np.arange(len(got.days)) < 50  # only the window's sessions are replayed
    inside = attacks.delayed(scorer, got, 5, window)
    assert inside.fills and all(window[c] for c, _, _ in inside.fills)
    assert not inside.daily[:, ~window].any()


def test_a_late_trade_outside_its_minutes_is_dropped(scorer):
    timed = lambda d, q: [Trade(AT, 1, 30, 60, "GC", exit_index=AT + 3)]  # noqa: E731
    got = scorer.score(timed, {}, ("GC",), *ALL)
    assert got.fills and len(attacks.delayed(scorer, got, 1, _all(got)).fills) == len(got.fills)
    assert not attacks.delayed(scorer, got, 2, _all(got)).fills  # its exit comes too soon
    last = lambda d, q: [Trade(p.MINUTES - 2, 1, 30, 60, "GC")]  # noqa: E731
    got = scorer.score(last, {}, ("GC",), *ALL)
    assert got.fills and not attacks.delayed(scorer, got, 2, _all(got)).fills  # past the session


def test_knowing_the_side_beats_the_coin_and_the_wrong_side_does_not(scorer):
    got, hit = _attacked(scorer, _knowing(scorer))
    assert got.total().sum() > np.percentile(hit.coin, steps.COIN_SHARE)
    wrong = lambda d, q: [replace(t, side=-t.side) for t in _knowing(scorer)(d, q)]  # noqa: E731
    got, hit = _attacked(scorer, wrong)
    assert got.total().sum() < np.percentile(hit.coin, steps.COIN_SHARE)


def test_an_edge_that_lives_one_minute_dies_late(scorer):
    got, hit = _attacked(scorer, _knowing(scorer, now_only=True))
    assert got.total().sum() > 0 and hit.late[attacks.DELAY] < 0
    _, hit = _attacked(scorer, _knowing(scorer, size=30))
    assert hit.late[attacks.DELAY] > 0  # on a wide stop, the edge still holds a minute later
