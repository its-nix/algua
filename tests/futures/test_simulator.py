from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

import pytest

from algua.futures.market import MES_TICK_SIZE, MinuteBar, fixture_schedule
from algua.futures.proposal import Proposal
from algua.futures.simulator import Fill, IncompleteEpisode, simulate

SESSION = fixture_schedule().on(date(2025, 1, 9))
MINUTE = timedelta(minutes=1)
START = SESSION.entry_cutoff - MINUTE
LONG = Proposal("signal", SESSION.contract.symbol, "long", 400, 392, 408)
SHORT = replace(LONG, side="short", stop_ticks=408, target_ticks=392)


def bar(offset, opening=400, high=400, low=400, close=400, volume=1):
    start = START + offset * MINUTE
    return MinuteBar(
        SESSION,
        SESSION.contract,
        start,
        start + MINUTE,
        "fixture",
        start,
        *(MES_TICK_SIZE * ticks for ticks in (opening, high, low, close)),
        volume,
    )


def run(proposal, bars, decision=None):
    return simulate("row", proposal, decision or bar(-1, high=420, low=380), bars)


@pytest.mark.parametrize("proposal", [LONG, SHORT])
def test_touch_and_expiry(proposal):
    bars = [bar(i) for i in range(6)]
    episode = run(proposal, bars + [bar(6, high=420, low=380)])
    assert episode.outcome == "expired"
    assert episode.entry is episode.exit is None
    assert episode.terminal_at == SESSION.entry_expiry
    assert episode.net_dollars == episode.fees == 0


@pytest.mark.parametrize(("proposal", "exit_ticks"), [(LONG, 391), (SHORT, 409)])
def test_next_bar_ambiguous_bracket_replay(proposal, exit_ticks):
    path = [bar(0, high=410, low=390)]
    result = run(proposal, path)
    assert result == run(proposal, iter(path))
    assert result.key == ("row", "signal")
    assert result.version == "mes-minute-fixture-v2"
    assert result.eligible_at == result.entry.minute == result.exit.minute == START
    assert result.outcome == "stop"
    assert (result.entry.ticks, result.exit.ticks) == (400, exit_ticks)
    assert result.gross_dollars == Decimal("-11.25")
    assert result.fees == Decimal("1.20")
    assert result.net_dollars == Decimal("-12.45")


@pytest.mark.parametrize(
    ("proposal", "opening", "outcome", "exit_ticks", "net"),
    [
        (LONG, 410, "target", 408, "8.80"),
        (SHORT, 390, "target", 392, "8.80"),
        (LONG, 408, "stop", 391, "-12.45"),
        (SHORT, 392, "stop", 409, "-12.45"),
    ],
)
def test_resting_bracket_open_before_ambiguous_range(proposal, opening, outcome, exit_ticks, net):
    path = [bar(0, high=401, low=399), bar(1, opening, high=410, low=390)]
    result = run(proposal, path)
    assert result.entry.minute == path[0].start
    assert result.entry.ticks == 400
    assert result.outcome == outcome
    assert result.exit.minute == path[1].start
    assert result.exit.ticks == exit_ticks
    assert result.net_dollars == Decimal(net)


@pytest.mark.parametrize(("proposal", "gap", "ticks"), [(LONG, 380, 379), (SHORT, 420, 421)])
def test_gap_stop(proposal, gap, ticks):
    result = run(proposal, [bar(0, high=401, low=399), bar(1, gap, gap, gap, gap)])
    assert result.outcome == "stop"
    assert result.exit.ticks == ticks
    assert result.net_dollars == Decimal("-27.45")


@pytest.mark.parametrize("proposal", [LONG, SHORT])
def test_target_requires_trade_after_entry(proposal):
    bars = [bar(0, high=409 if proposal == LONG else 401, low=399 if proposal == LONG else 391)]
    # Touch only the favorable limit on the second minute.
    bars.append(bar(1, high=408) if proposal == LONG else bar(1, low=392))
    bars.append(bar(2, high=409) if proposal == LONG else bar(2, low=391))
    result = run(proposal, bars)
    assert result.outcome == "target"
    assert result.exit.minute == bars[2].start
    assert result.net_dollars == Decimal("8.80")


def test_timer_flatten_early_close():
    bars = [bar(0, low=399)] + [bar(i) for i in range(1, 11)]
    bars += [bar(11, volume=0), bar(12, 402, 404, 389, 400)]
    result = run(LONG, bars)
    assert result.outcome == "force_flat"
    assert result.exit.minute == SESSION.timed_exit + MINUTE
    assert result.exit.ticks == 401
    assert result.net_dollars == Decimal("0.05")


def test_cutoff_and_flat():
    assert run(LONG, [], bar(0)).outcome == "cutoff"
    flat = Proposal("signal", SESSION.contract.symbol, "flat")
    assert run(flat, []).outcome == "flat"


@pytest.mark.parametrize(
    ("bars", "entry"),
    [([], None), ([bar(1)], None), ([bar(0), bar(0)], None), ([bar(0, low=399)], Fill(START, 400))],
)
def test_incomplete_or_ambiguous_history(bars, entry):
    with pytest.raises(IncompleteEpisode) as caught:
        run(LONG, bars)
    assert caught.value.entry == entry
    assert caught.value.fees == (Decimal("0.60") if entry else 0)


@pytest.mark.parametrize(
    "bad",
    [
        replace(LONG, entry_ticks=True),
        replace(LONG, stop_ticks=401),
        replace(LONG, entry_ticks=Decimal("400.1")),
        replace(LONG, target_ticks=2**31),
        replace(LONG, entry_ticks=float("nan")),
        replace(LONG, contract="MES"),
    ],
)
def test_invalid_proposal(bad):
    with pytest.raises(ValueError):
        run(bad, [])


def test_nonselected_outright_and_untraded_decision():
    other = fixture_schedule().on(date(2026, 3, 16)).contract
    with pytest.raises(ValueError):
        run(LONG, [replace(bar(0), contract=other)])
    with pytest.raises(ValueError):
        run(LONG, [], bar(-1, volume=0))


@pytest.mark.parametrize("fill_bar", [bar(0, 399, 409, 399, 400), bar(0, 400, 409, 399, 409)])
def test_entry_bar_can_prove_target_after_fill(fill_bar):
    result = run(LONG, [fill_bar])
    assert result.outcome == "target"
    assert result.entry.minute == result.exit.minute == fill_bar.start


def test_untraded_minutes_cannot_fill_or_certify_flat():
    quiet = [bar(i, low=399, volume=0) for i in range(16)]
    assert run(LONG, quiet).outcome == "expired"
    with pytest.raises(IncompleteEpisode, match="flat") as caught:
        run(LONG, [bar(0, low=399), *quiet[1:]])
    assert caught.value.entry == Fill(START, 400)
    assert caught.value.fees == Decimal("0.60")
