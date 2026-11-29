from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, localcontext

import pytest

from algua.futures.market import (
    MES_TICK_SIZE,
    MES_TICK_VALUE_CENTS,
    MES_TICK_VALUE_USD,
    MarketSchedule,
    MarketSession,
    MESContract,
    MinuteBar,
    fixture_schedule,
    mes_price_ticks,
    mes_tick_price,
    mes_wire_price,
)


def utc(value):
    return datetime.fromisoformat(value).replace(tzinfo=UTC)


MARCH = MESContract("MESH2026", date(2026, 3, 20), date(2026, 3, 16))
JUNE = MESContract("MESM2026", date(2026, 6, 18), date(2026, 6, 15))
MARCH25 = MESContract("MESH2025", date(2025, 3, 21), date(2025, 3, 17))


def session(day, start, end, contract=MARCH):
    return MarketSession(date.fromisoformat(day), utc(start), utc(end), contract)


BEFORE_DST = session("2026-03-06", "2026-03-05T23:00", "2026-03-06T22:00")
AFTER_DST = session("2026-03-09", "2026-03-08T22:00", "2026-03-09T21:00")
BEFORE_ROLL = session("2026-03-13", "2026-03-12T22:00", "2026-03-13T21:00")
AFTER_ROLL = session("2026-03-16", "2026-03-15T22:00", "2026-03-16T21:00", JUNE)
ORDINARY = session("2025-01-08", "2025-01-07T23:00", "2025-01-08T22:00", MARCH25)
EARLY = session("2025-01-09", "2025-01-08T23:00", "2025-01-09T14:30", MARCH25)


@pytest.mark.parametrize(
    ("row", "deadline"),
    [
        (BEFORE_DST, "2026-03-06T21:00"),
        (AFTER_DST, "2026-03-09T20:00"),
        (ORDINARY, "2025-01-08T21:00"),
        (EARLY, "2025-01-09T14:30"),
    ],
)
def test_deadlines_use_one_dated_session(row, deadline):
    flat = utc(deadline)
    assert row.flat_check == flat
    assert row.timed_exit == flat - timedelta(minutes=5)
    assert row.entry_expiry == flat - timedelta(minutes=10)
    assert row.entry_cutoff == flat - timedelta(minutes=15)
    assert row.allows_entry(row.opens_at)
    assert not row.allows_entry(row.opens_at - timedelta(seconds=1))
    assert row.allows_entry(row.entry_cutoff - timedelta(seconds=1))
    assert not row.allows_entry(row.entry_cutoff)


def test_lookup_uses_exchange_trade_date_and_half_open_interval():
    schedule = MarketSchedule((AFTER_DST, BEFORE_DST))
    assert schedule.at(utc("2026-03-08T22:00")) == AFTER_DST
    assert schedule.on(date(2026, 3, 9)) == AFTER_DST
    with pytest.raises(ValueError):
        schedule.at(AFTER_DST.closes_at)
    with pytest.raises(ValueError):
        schedule.on(date(2026, 3, 10))
    with pytest.raises(ValueError):
        schedule.at(datetime(2026, 3, 9))


def test_schedule_rejects_duplicate_dates_and_overlapping_intervals():
    with pytest.raises(ValueError):
        MarketSchedule((BEFORE_ROLL, BEFORE_ROLL))
    with pytest.raises(ValueError):
        MarketSchedule(
            (ORDINARY, replace(EARLY, opens_at=ORDINARY.closes_at - timedelta(minutes=1)))
        )


def test_contract_switch_requires_three_confirmed_zero_counts():
    schedule = MarketSchedule((BEFORE_ROLL, AFTER_ROLL))
    assert schedule.select_contract(BEFORE_ROLL.opens_at, MARCH, 1, 0, 0) == MARCH
    assert schedule.select_contract(AFTER_ROLL.opens_at, MARCH, 0, 0, 0) == JUNE
    for state in [(1, 0, 0), (0, 1, 0), (0, 0, 1), (0, 0, None), (False, 0, 0)]:
        with pytest.raises(ValueError):
            schedule.select_contract(AFTER_ROLL.opens_at, MARCH, *state)

    mid_session = AFTER_ROLL.opens_at + timedelta(hours=4)
    with pytest.raises(ValueError):
        schedule.select_contract(mid_session, MARCH, 0, 0, 0)
    with pytest.raises(ValueError):
        schedule.select_contract(mid_session, None, 0, 0, 0)
    assert schedule.select_contract(mid_session, JUNE, 1, 0, 0) == JUNE


@pytest.mark.parametrize("symbol", ["MES", "MES.c.0", "MESH6", "MESH2025", "MNQH2026"])
def test_contract_requires_canonical_matching_outright_symbol(symbol):
    with pytest.raises(ValueError):
        replace(MARCH, symbol=symbol)


def test_schedule_rejects_contract_on_or_after_roll_and_malformed_session():
    with pytest.raises(ValueError):
        replace(AFTER_ROLL, contract=MARCH)
    with pytest.raises(ValueError):
        replace(MARCH, roll_date=MARCH.expiry)
    with pytest.raises(ValueError):
        replace(EARLY, closes_at=EARLY.opens_at)
    with pytest.raises(ValueError):
        replace(EARLY, trade_date=date(2025, 1, 10))


def bar():
    start = utc("2026-03-08T22:00")
    return MinuteBar(
        AFTER_DST,
        MARCH,
        start,
        start + timedelta(minutes=1),
        "databento",
        start,
        Decimal("6010"),
        Decimal("6010.50"),
        Decimal("6009.75"),
        Decimal("6010.25"),
        7,
    )


def test_bar_retains_actual_prices_interval_source_and_trading_date():
    minute = bar()
    assert minute.session.trade_date == date(2026, 3, 9)
    assert minute.session.contract.symbol == "MESH2026"
    assert minute.close == Decimal("6010.25")
    assert minute.source_timestamp == minute.start
    assert minute.end == utc("2026-03-08T22:01")
    last_start = AFTER_DST.closes_at - timedelta(minutes=1)
    assert replace(minute, start=last_start, end=AFTER_DST.closes_at).start == last_start


@pytest.mark.parametrize(
    "fields",
    [
        {"open": Decimal("6010.01")},
        {"high": Decimal("NaN")},
        {"close": Decimal("Infinity")},
        {"low": Decimal(0)},
        {"high": Decimal("6010")},
        {"volume": -1},
        {"volume": True},
        {"source": "  "},
        {"source_timestamp": datetime(2026, 3, 9)},
        {"start": utc("2026-03-08T21:59"), "end": utc("2026-03-08T22:00")},
        {"start": utc("2026-03-08T22:00:01"), "end": utc("2026-03-08T22:01:01")},
        {"end": utc("2026-03-08T22:02")},
    ],
)
def test_invalid_minute_is_refused(fields):
    with pytest.raises(ValueError):
        replace(bar(), **fields)


def test_reusable_fixtures_match_pinned_exchange_dates_and_importer_minute():
    schedule = fixture_schedule()
    for row in (ORDINARY, EARLY, BEFORE_DST, AFTER_DST, BEFORE_ROLL, AFTER_ROLL):
        assert schedule.on(row.trade_date) == row
    november = schedule.at(utc("2026-11-25T15:30"))
    assert november.contract.symbol == "MESZ2026"
    assert november.contract.contract_month == "2026-12"
    assert november.opens_at == utc("2026-11-24T23:00")
    assert november.closes_at == utc("2026-11-25T22:00")


def test_bar_preserves_actual_outright_independently_of_selected_contract():
    old = replace(
        bar(),
        session=AFTER_ROLL,
        start=AFTER_ROLL.opens_at,
        source_timestamp=AFTER_ROLL.opens_at,
        end=AFTER_ROLL.opens_at + timedelta(minutes=1),
    )
    active = replace(old, contract=JUNE, close=Decimal("6010.50"))
    assert old.contract == MARCH and active.contract == JUNE
    assert old.session == active.session and old.session.contract == JUNE
    assert old.start == active.start and old.close != active.close


def test_missing_dates_cannot_be_swallowed_by_overlong_session():
    with pytest.raises(ValueError):
        replace(AFTER_DST, opens_at=BEFORE_DST.closes_at)


@pytest.mark.parametrize(
    "changed", [{"roll_date": date(2026, 3, 17)}, {"expiry": date(2026, 3, 19)}]
)
def test_one_symbol_cannot_have_conflicting_contract_metadata(changed):
    conflicting = replace(AFTER_DST, contract=replace(MARCH, **changed))
    with pytest.raises(ValueError):
        MarketSchedule((BEFORE_DST, conflicting))


def test_tick_units_keep_their_serialized_economics():
    assert str(MES_TICK_SIZE) == "0.25"
    assert str(MES_TICK_VALUE_USD) == "1.25"
    assert type(MES_TICK_VALUE_CENTS) is int and MES_TICK_VALUE_CENTS == 125


@pytest.mark.parametrize("ticks", [-3, 0, 1, 3, 23999, 24000, 24001, 24002, 24003, 2**31 - 1])
def test_tick_price_round_trip_is_exact(ticks):
    price = mes_tick_price(ticks)
    assert mes_price_ticks(price) == ticks
    assert mes_wire_price(ticks) == float(price) == ticks / 4
    assert type(mes_wire_price(ticks)) is float
    with localcontext(prec=3):
        assert mes_price_ticks(price) == ticks


def test_equivalent_spellings_share_one_tick_count():
    spellings = ["6000.25", "6000.250", "6000.2500", "600025E-2", "6.00025E3"]
    assert {mes_price_ticks(Decimal(v)) for v in spellings} == {24001}


@pytest.mark.parametrize(
    "price",
    [
        Decimal("6000.1"),
        Decimal("6000.125"),
        Decimal("6000.2500000000000000000000000001"),
        Decimal("NaN"),
        Decimal("sNaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
        6000.25,
        24001,
        "6000.25",
    ],
)
def test_off_tick_or_non_decimal_prices_are_rejected(price):
    with pytest.raises(ValueError):
        mes_price_ticks(price)


@pytest.mark.parametrize("ticks", [True, 1.0, Decimal(4), "4", None])
def test_tick_counts_must_be_integers(ticks):
    with pytest.raises(ValueError):
        mes_tick_price(ticks)
    with pytest.raises(ValueError):
        mes_wire_price(ticks)
