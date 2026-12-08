"""Per-signal time exits (futures funnel spec B8): simulator outcomes and the idea harness seam."""

from dataclasses import replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from algua.futures.intraday_ideas import Candidate, _replay, _session
from algua.futures.market import (
    MES_TICK_SIZE,
    MarketSession,
    MESContract,
    MinuteBar,
    fixture_schedule,
)
from algua.futures.proposal import Proposal
from algua.futures.simulator import TIME_EXIT_VERSION, VERSION, simulate

SESSION = fixture_schedule().on(date(2025, 1, 9))
MINUTE = timedelta(minutes=1)
START = SESSION.entry_cutoff - MINUTE
LONG = Proposal("signal", SESSION.contract.symbol, "long", 400, 392, 408)
SHORT = replace(LONG, side="short", stop_ticks=408, target_ticks=392)


def bar(offset, opening=400, high=400, low=400, close=400, volume=1):
    start = START + offset * MINUTE
    ohlc = (MES_TICK_SIZE * ticks for ticks in (opening, high, low, close))
    return MinuteBar(SESSION, SESSION.contract, start, start + MINUTE, "fixture", start, *ohlc,
                     volume)


def run(proposal, bars, exit_at=None):
    return simulate("row", proposal, bar(-1, high=420, low=380), bars, exit_at)


@pytest.mark.parametrize(("proposal", "fill", "opening", "ticks", "net"), [
    (LONG, {"low": 399}, 404, 403, "2.55"),
    (SHORT, {"high": 401}, 396, 397, "2.55"),
    (LONG, {"low": 399}, 397, 396, "-6.20"),
])
def test_time_exit_leaves_at_the_open_with_slippage(proposal, fill, opening, ticks, net):
    bars = [bar(0, **fill), bar(1), bar(2, opening, high=opening, low=opening, close=opening)]
    result = run(proposal, bars, exit_at=bars[2].start)
    assert result.outcome == "time_exit"
    assert result.version == TIME_EXIT_VERSION
    assert (result.entry.ticks, result.exit.ticks) == (400, ticks)
    assert result.exit.minute == bars[2].start
    assert result.net_dollars == Decimal(net)


def test_unfilled_entry_is_cancelled_at_the_exit_minute():
    bars = [bar(0), bar(1), bar(2, low=390)]
    result = run(LONG, bars, exit_at=bars[2].start)
    assert result.outcome == "expired"
    assert result.entry is None
    assert result.terminal_at == bars[2].start
    assert result.fees == 0


def test_open_gapping_through_the_stop_is_still_a_stop():
    bars = [bar(0, low=399), bar(1, 390, 390, 390, 390)]
    result = run(LONG, bars, exit_at=bars[1].start)
    assert result.outcome == "stop"
    assert result.exit.ticks == 389


def test_bracket_still_wins_before_the_exit_minute():
    bars = [bar(0, low=399), bar(1, high=409), bar(2)]
    assert run(LONG, bars, exit_at=bars[2].start).outcome == "target"


def test_session_timed_exit_applies_when_it_comes_first():
    bars = [bar(0, low=399)] + [bar(i) for i in range(1, 12)]
    late = SESSION.timed_exit + 2 * MINUTE
    result = run(LONG, bars, exit_at=late)
    assert result.outcome == "force_flat"
    assert result.version == TIME_EXIT_VERSION


def test_no_exit_keeps_the_fixed_bracket_version():
    assert run(LONG, [bar(0, low=399), bar(1, high=409)]).version == VERSION


def test_exit_must_follow_the_decision():
    with pytest.raises(ValueError, match="time exit"):
        run(LONG, [bar(0)], exit_at=START)


CT = ZoneInfo("America/Chicago")
CONTRACT = MESContract("MESZ2023", date(2023, 12, 15), date(2023, 12, 14))


def cash_session(day: date, prices: dict[int, float]) -> tuple[MinuteBar, ...]:
    session = MarketSession(day, datetime.combine(day - timedelta(days=1), time(17), CT),
                            datetime.combine(day, time(16), CT), CONTRACT)
    start = datetime.combine(day, time(8, 30), CT)
    out = []
    for i in range(390):
        price = Decimal(str(prices.get(i, 4500.0)))
        begin = start + timedelta(minutes=i)
        out.append(MinuteBar(session, CONTRACT, begin, begin + MINUTE, "t", begin + MINUTE,
                             price, price, price, price, 5))
    return tuple(out)


def test_harness_passes_exit_index_to_the_simulator():
    bars = cash_session(date(2023, 11, 21), {11: 4499.75, 30: 4501.0})
    episode = _replay("row", bars, Candidate(10, 1, 8, 40, exit_index=30))
    assert episode.outcome == "time_exit"
    assert episode.exit.minute == bars[30].start
    assert episode.net_dollars == Decimal("2.55")


@pytest.mark.parametrize("exit_index", [10, 11, 390])
def test_harness_skips_an_exit_that_cannot_follow_the_entry(exit_index):
    bars = cash_session(date(2023, 11, 21), {11: 4499.75})

    def rule(_bars, _prior, _p):
        return [Candidate(10, 1, 8, 40, exit_index=exit_index)]

    assert _session("row", bars, bars, None, rule, {})["attempts"] == []
