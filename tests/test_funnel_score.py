"""Scoring a rule on an invented panel of every funnel market (no licensed data)."""

from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from algua.funnel import panel as p
from algua.funnel import score as s
from algua.funnel.engine import Trade, net_r, replay
from algua.markets.specs import GROUPS

ALL = (date(2015, 1, 1), date(2016, 1, 1))
TEN = p.index(10)


@pytest.fixture(scope="module")
def scorer():
    return s.Scorer(p.synthetic(80))


def _buy(day, params):
    return [Trade(TEN, 1, params["stop"], 2 * params["stop"], m) for m in day.markets]


def test_daily_result_is_the_sum_of_each_markets_trades(scorer):
    got = scorer.score(_buy, {"stop": 30}, GROUPS["metals"], *ALL)
    assert got.daily.shape == (2, 80) and len(got.days) == 80
    assert (got.daily[:, : s.ADR_DAYS] == 0).all()  # no size without 20 earlier sessions
    bars = scorer.panel.bars["HG"][50]
    trade = Trade(TEN, 1, 30, 60, "HG")
    assert got.daily[1, 50] == pytest.approx(net_r(trade, replay(bars, trade)))
    assert got.total()[50] == pytest.approx(got.daily[:, 50].sum())
    assert (got.gross >= got.daily).all() and got.trades.max() == 1


def test_a_rule_that_peeks_is_refused(scorer):
    def peeks(day, params):
        bars = day.bars["SP"]
        return [Trade(TEN, 1 if bars[-1, 3] > bars[TEN, 3] else -1, 30, 60)] if day.markets else []

    def picks_winners(day, params):
        bars = day.bars["SP"]
        return [Trade(TEN, 1, 30, 60)] if bars[TEN + 200, 3] > bars[TEN, 3] + 40 else []

    for rule in (peeks, picks_winners):
        with pytest.raises(s.LookAhead):
            scorer.score(rule, {}, ("SP",), *ALL)


def test_group_goes_on_without_an_absent_market():
    panel = p.synthetic(80)
    contract = panel.contract["HG"].copy()
    contract[60:] = 0
    short = replace(panel, contract=panel.contract | {"HG": contract})
    got = s.Scorer(short).score(_buy, {"stop": 30}, GROUPS["metals"], *ALL)
    assert got.trades[1, 60:].sum() == 0 and got.trades[0, 60:].sum() > 0


def test_a_trade_on_an_absent_market_or_an_untraded_minute_is_not_taken():
    panel = p.synthetic(80)
    bars, contract = np.array(panel.bars["HG"]), panel.contract["HG"].copy()
    bars[40, TEN, 4], contract[60:] = 0, 0
    thin = replace(panel, bars=panel.bars | {"HG": bars},
                   contract=panel.contract | {"HG": contract})

    def rule(day, params):
        return [Trade(TEN, 1, 30, 60, m) for m in ("GC", "HG")]

    got = s.Scorer(thin).score(rule, {}, GROUPS["metals"], *ALL)
    taken = {(col, t.market) for col, t, _ in got.fills}
    assert {(40, "GC"), (70, "GC"), (41, "HG")} <= taken
    assert not {(40, "HG"), (70, "HG")} & taken


def test_one_position_per_market_at_a_time(scorer):
    def many(day, params):
        return [Trade(TEN + k, 1, 5000, 10000, m) for k in (1, 0, 2) for m in day.markets]

    got = scorer.score(many, {}, ("SP", "ZN"), *ALL)
    assert got.trades.max() == 1
    assert {t.index for _, t, f in got.fills if f.entry_minute is not None} == {TEN}


def test_sizes_and_history_use_only_earlier_sessions(scorer):
    day = scorer.day(40, ("CL",))
    bars = scorer.panel.bars["CL"]
    ranges = [bars[i, :, 1].max() - bars[i, :, 2].min() for i in range(20, 40)]
    assert day.adr["CL"] == pytest.approx(np.mean(ranges))
    assert len(day.history["CL"]) == 40 and day.history["CL"][-1, 3] == bars[39, -1, 3]
    assert (day.prior("CL", 1) == bars[39]).all() and day.prior("CL", 41) is None
    with pytest.raises(ValueError, match="1 to 60"):
        day.prior("CL", 0)


def test_control_takes_the_same_minute_and_side_on_another_day(scorer):
    got = scorer.score(_buy, {"stop": 30}, ("GC",), *ALL)
    peers = scorer._peers("GC", list(range(80)))
    peer, peer_adr = peers[50]
    assert peer != 50 and sorted(j for j, _ in peers.values()) == sorted(peers)
    size = round(30 * peer_adr / scorer.day(50, ("GC",)).adr["GC"])
    there = Trade(TEN, 1, size, 2 * size, "GC")
    want = net_r(there, replay(scorer.panel.bars["GC"][peer], there))
    assert got.control[0, 50] == pytest.approx(want)


def test_a_rule_cannot_change_history(scorer):
    def rule(day, params):
        day.history["GC"][:] = 0
        return []

    with pytest.raises(s.IdeaFault, match="ValueError$") as got:  # without the rule's own text
        scorer.score(rule, {}, ("GC",), *ALL)
    assert "read-only" in str(got.value.__cause__)


def test_trading_a_market_outside_the_card_is_refused(scorer):
    with pytest.raises(ValueError, match="not one of the idea's markets"):
        scorer.score(lambda day, p: [Trade(TEN, 1, 30, 60, "CL")], {}, ("SP",), *ALL)


def test_a_trade_under_2r_stops_the_idea(scorer):
    """The owner's 2R rule (2026-12-17): every target at least twice its stop."""
    with pytest.raises(s.UnderTwoR, match="at least 2R"):
        scorer.score(lambda day, p: [Trade(TEN, 1, 30, 59, m) for m in day.markets], {},
                     ("GC",), *ALL)
    got = scorer.score(lambda day, p: [Trade(TEN, 1, 30, 60, m) for m in day.markets], {},
                       ("GC",), *ALL)
    assert got.fills
