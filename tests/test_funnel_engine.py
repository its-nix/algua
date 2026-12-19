"""The funnel's trade simulator: the old desk rules on any market (no licensed data)."""

import random
from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from algua.funnel import engine as e
from algua.funnel import panel as p
from algua.funnel.engine import Trade
from algua.futures import screen_v3 as v3
from algua.futures.intraday_ideas import Candidate, _replay, _t
from algua.futures.synthetic_sessions import synthetic_sessions

CASH = p.index(8, 30)


def _grid(bars) -> np.ndarray:
    """An old cash session placed on the new grid."""
    grid = np.zeros((p.MINUTES, 5), dtype=np.int32)
    for k, b in enumerate(bars):
        grid[CASH + k] = [_t(b.open), _t(b.high), _t(b.low), _t(b.close), b.volume]
    return grid


def _flat(price: int = 10_000) -> np.ndarray:
    return np.tile(np.array([price, price, price, price, 5], dtype=np.int32), (p.MINUTES, 1))


def _set(bars: np.ndarray, minute: int, o: int, h: int, lo: int, c: int) -> None:
    bars[minute] = [o, h, lo, c, 5]


def test_replay_matches_the_old_simulator():
    rng = random.Random(20261215)
    sessions = list(synthetic_sessions(60, date(2023, 9, 1)).values())
    seen = set()
    for n in range(3000):
        bars = list(sessions[n % len(sessions)])
        i = rng.randrange(0, 385)
        for k in rng.sample(range(390), 60):  # untraded minutes, never from 14:55 on
            if k != i and k < 385:
                bars[k] = replace(bars[k], volume=0)
        exit_index = rng.choice([None, None, i + rng.randint(2, 200)])
        if exit_index is not None and exit_index >= 385:
            exit_index = None
        old = Candidate(i, rng.choice((1, -1)), rng.randint(4, 60), rng.randint(4, 90), exit_index,
                        rng.choice([None, None, rng.randint(3, 40)]),
                        rng.choice([None, None, rng.randint(3, 30)]))
        episode = _replay("parity", bars, old)
        new = Trade(CASH + i, old.side, old.stop, old.target, "SP",
                    None if exit_index is None else CASH + exit_index, old.trail, old.breakeven)
        fill = e.replay(_grid(bars), new)
        seen.add(fill.outcome)
        assert fill.outcome == episode.outcome
        assert fill.over == CASH + (episode.terminal_at - bars[0].start).seconds // 60
        for restate in (True, False):
            assert e.net_r(new, fill, restate) == pytest.approx(
                v3.net_r(episode, old.stop, restate), abs=1e-9)
        if episode.entry is not None:
            assert fill.entry_minute == CASH + (episode.entry.minute - bars[0].start).seconds // 60
    assert seen == {"target", "stop", "time_exit", "force_flat", "expired", "cutoff"}


def test_nothing_happens_on_an_untraded_minute():
    bars, i = _flat(), p.index(3)
    _set(bars, i + 1, 10_000, 10_000, 9_950, 9_950)  # would fill and stop, but has no volume
    bars[i + 1, 4] = 0
    assert e.replay(bars, Trade(i, 1, 10, 10, "HG")).outcome == "expired"
    bars[i, 4] = 0
    with pytest.raises(ValueError, match="no trades"):
        e.replay(bars, Trade(i, 1, 10, 10, "HG"))


def test_night_exits_pay_two_ticks():
    night, day = (e.Fill("stop", 0, 1, 100, p.index(hour), 90) for hour in (3, 9))

    def cost(market, fill):
        return e.cost_ticks(market, fill, "limit")

    assert cost("SP", night) - cost("SP", day) == pytest.approx(1.0)
    assert e.cost_ticks("SP", day, "limit") == pytest.approx(2 * 0.48 + 1)
    # The micro euro moves in steps of two full-size ticks.
    assert cost("6E", night) - cost("6E", day) == pytest.approx(2.0)
    target = e.Fill("target", 0, 1, 100, p.index(3), 110)
    assert e.cost_ticks("SP", target, "limit") == pytest.approx(2 * 0.48)


def test_position_is_closed_when_nothing_trades_at_the_end():
    bars, i = _flat(), p.index(10)
    _set(bars, i + 1, 9_999, 10_000, 9_998, 10_003)
    _set(bars, i + 2, 10_003, 10_004, 10_003, 10_004)
    bars[i + 3 :, 4] = 0
    fill = e.replay(bars, Trade(i, 1, 50, 50, "NG"))
    assert (fill.outcome, fill.exit, fill.exit_minute) == ("force_flat", 10_004, None)
    assert e.cost_ticks("NG", fill, "limit") == pytest.approx(2 * 0.6 + 2)


def test_costs_are_restated_only_downward():
    level = round(p.TRADED["SP"].level / p.TRADED["SP"].tick)
    for entry, share in ((level // 2, 0.5), (level, 1.0), (2 * level, 1.0)):
        trade = Trade(p.index(9), 1, 10, 10)
        fill = e.Fill("target", 0, 1, entry, p.index(10), entry + 10)
        assert e.net_r(trade, fill) == pytest.approx(1 - 0.96 * share / 10, abs=1e-4)
        assert e.net_r(trade, fill, restate=False) == pytest.approx(1 - 0.96 / 10)


def test_bad_trades_are_refused():
    for bad in ({"stop": 0}, {"target": -1}, {"side": 2}, {"market": "FDAX"}, {"exit_index": 11},
                {"trail": 0}, {"index": p.MINUTES}, {"stop": 2.5}, {"index": 10.0},
                {"side": 1.0}, {"stop": True}, {"exit_index": 20.0}, {"trail": "3"}):
        with pytest.raises(ValueError):
            Trade(**{"index": 10, "side": 1, "stop": 5, "target": 5} | bad)
