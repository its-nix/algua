"""Trailing and break-even stops (futures funnel spec B8b): simulator outcomes and harness seam."""

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

import pytest

from algua.futures.intraday_ideas import Candidate, _replay, exit_problem
from algua.futures.market import MES_TICK_SIZE, MinuteBar, fixture_schedule
from algua.futures.proposal import Proposal
from algua.futures.simulator import (
    MANAGED_STOP_VERSION,
    TIME_EXIT_VERSION,
    VERSION,
    simulate,
)
from algua.futures.vol_search import _episodes
from tests.futures.test_time_exit import cash_session

SESSION = fixture_schedule().on(date(2025, 1, 9))
MINUTE = timedelta(minutes=1)
START = SESSION.entry_cutoff - MINUTE
LONG = Proposal("signal", SESSION.contract.symbol, "long", 400, 392, 420)
SHORT = replace(LONG, side="short", stop_ticks=408, target_ticks=380)


def bar(offset, opening=400, high=None, low=None, close=None, volume=1):
    high = max(opening, close or opening) if high is None else high
    low = min(opening, close or opening) if low is None else low
    close = opening if close is None else close
    start = START + offset * MINUTE
    ohlc = (MES_TICK_SIZE * ticks for ticks in (opening, high, low, close))
    return MinuteBar(SESSION, SESSION.contract, start, start + MINUTE, "fixture", start, *ohlc,
                     volume)


def run(proposal, bars, exit_at=None, trail=None, breakeven=None):
    return simulate("row", proposal, bar(-1, high=430, low=370), bars, exit_at, trail, breakeven)


def test_trailing_stop_follows_the_best_high_and_exits_on_the_next_minute():
    bars = [bar(0, low=399), bar(1, 400, high=405), bar(2, 404, low=401)]
    result = run(LONG, bars, trail=3)
    assert (result.outcome, result.version) == ("stop", MANAGED_STOP_VERSION)
    assert (result.exit.minute, result.exit.ticks) == (bars[2].start, 401)
    assert result.net_dollars == Decimal("0.05")


def test_short_trailing_stop_mirrors_the_long():
    bars = [bar(0, high=401), bar(1, 400, low=395), bar(2, 396, high=399)]
    result = run(SHORT, bars, trail=3)
    assert result.outcome == "stop"
    assert (result.exit.minute, result.exit.ticks) == (bars[2].start, 399)


def test_a_minute_never_hits_the_stop_it_raised():
    bars = [bar(0, low=399), bar(1, 400, high=410, low=398), bar(2, 400)]
    result = run(LONG, bars, trail=3)
    assert result.exit.minute == bars[2].start
    assert result.exit.ticks == 399  # opened through the 407 stop, minus slippage


def test_fill_minute_ratchets_from_its_close_not_its_high():
    # Filled during the minute: its high may have come before the fill, so only the close counts.
    bars = [bar(0, 400, high=410, low=399, close=400), bar(1, 400, low=398), bar(2, 396)]
    result = run(LONG, bars, trail=3)
    assert result.exit.minute == bars[2].start
    assert result.exit.ticks == 395


def test_break_even_moves_the_stop_to_the_entry_once_in_profit():
    bars = [bar(0, low=399), bar(1, 400, high=404), bar(2, 401, low=400)]
    result = run(LONG, bars, breakeven=4)
    assert result.outcome == "stop"
    assert result.exit.ticks == 399
    assert result.net_dollars == Decimal("-2.45")


def test_break_even_waits_for_its_threshold():
    bars = [bar(0, low=399), bar(1, 400, high=403), bar(2, 401, low=400), bar(3, 421)]
    assert run(LONG, bars, breakeven=4).outcome == "target"


def test_a_wide_trail_never_loosens_the_initial_stop():
    bars = [bar(0, low=399), bar(1, 400, high=405), bar(2, 393, low=393), bar(3, 391)]
    result = run(LONG, bars, trail=20)
    assert result.exit.minute == bars[3].start
    assert result.exit.ticks == 390


def test_managed_stop_with_a_time_exit_keeps_the_managed_version():
    bars = [bar(0, low=399), bar(1, 402), bar(2, 403)]
    result = run(LONG, bars, exit_at=bars[2].start, trail=8)
    assert (result.outcome, result.version) == ("time_exit", MANAGED_STOP_VERSION)


def test_versions_without_a_managed_stop_are_unchanged():
    bars = [bar(0, low=399), bar(1, 402), bar(2, 403)]
    assert run(LONG, bars, exit_at=bars[2].start).version == TIME_EXIT_VERSION
    assert run(LONG, [bar(0, low=399), bar(1, 421)]).version == VERSION


@pytest.mark.parametrize("kwargs", [{"trail": 0}, {"breakeven": -1}, {"trail": 2.5}])
def test_managed_stop_must_be_positive_integer_ticks(kwargs):
    with pytest.raises(ValueError, match="trail and breakeven"):
        run(LONG, [bar(0, low=399)], **kwargs)


def test_harness_passes_the_managed_stop_to_the_simulator():
    bars = cash_session(date(2023, 11, 21), {11: 4499.75, 20: 4502.0, 21: 4500.0})
    episode = _replay("row", bars, Candidate(10, 1, 8, 40, trail=4))
    assert (episode.outcome, episode.version) == ("stop", MANAGED_STOP_VERSION)
    assert episode.exit.minute == bars[21].start


@pytest.mark.parametrize("kwargs", [{"trail": 0}, {"breakeven": -4}])
def test_harness_skips_an_invalid_managed_stop(kwargs):
    bars = cash_session(date(2023, 11, 21), {11: 4499.75})
    candidate = Candidate(10, 1, 8, 40, **kwargs)
    assert exit_problem(candidate, len(bars))
    assert list(_episodes([candidate], bars, 40.0, ())) == []
