"""Market and stop entries in the funnel's engine, and the limit entry left as it was."""

import random

import numpy as np
import pytest

from algua.funnel import engine as e
from algua.funnel import panel as p
from algua.funnel.engine import Trade
from algua.markets.specs import SPECS

DAY, NIGHT = p.index(9), p.index(3)  # the S&P's main hours are 08:30 to 15:00


def _flat(price: int = 10_000) -> np.ndarray:
    return np.tile(np.array([price, price, price, price, 5], dtype=np.int32), (p.MINUTES, 1))


def _set(bars: np.ndarray, minute: int, o: int, h: int, lo: int, c: int, v: int = 5) -> None:
    bars[minute] = [o, h, lo, c, v]


def _slip(market: str) -> float:
    traded = p.TRADED[market]
    return SPECS[traded.costed].tick / traded.tick


def test_a_market_entry_fills_at_the_next_traded_open():
    bars, i = _flat(), DAY
    bars[i + 1, 4] = 0  # no trade: nothing happens
    _set(bars, i + 2, 10_004, 10_006, 10_003, 10_005)
    _set(bars, i + 3, 10_005, 10_015, 10_005, 10_014)
    fill = e.replay(bars, Trade(i, 1, 5, 10, "SP", entry="market"))
    assert (fill.outcome, fill.entry_minute, fill.entry) == ("target", i + 2, 10_004)
    assert (fill.exit_minute, fill.exit) == (i + 3, 10_014)  # target counts from the fill
    assert e.gross_r(Trade(i, 1, 5, 10, "SP", entry="market"), fill) == pytest.approx(2.0)


def test_a_market_entry_stops_from_its_fill_in_the_same_minute():
    bars, i = _flat(), DAY
    _set(bars, i + 1, 10_000, 10_020, 9_990, 9_995)  # touches both: counts as the stop
    fill = e.replay(bars, Trade(i, -1, 8, 8, "SP", entry="market"))
    assert (fill.outcome, fill.entry, fill.exit) == ("stop", 10_000, 10_008)


def test_a_stop_entry_fills_at_its_level_when_price_reaches_it():
    bars, i = _flat(), DAY
    _set(bars, i + 1, 10_000, 10_002, 9_999, 10_001)  # short of the level
    _set(bars, i + 2, 10_001, 10_003, 10_000, 10_003)  # at the level: fills
    _set(bars, i + 3, 10_003, 10_014, 10_003, 10_013)
    trade = Trade(i, 1, 5, 10, "SP", entry="stop", offset=3)
    fill = e.replay(bars, trade)
    assert (fill.outcome, fill.entry_minute, fill.entry, fill.exit) == ("target", i + 2, 10_003,
                                                                        10_013)
    short = Trade(i, -1, 5, 10, "SP", entry="stop", offset=1)
    fill = e.replay(bars, short)
    assert (fill.entry_minute, fill.entry) == (i + 1, 9_999)


def test_a_stop_entry_that_is_never_reached_expires():
    bars, i = _flat(), DAY
    _set(bars, i + 1, 10_000, 10_002, 9_950, 9_960)  # falls away: a limit would have filled
    assert e.replay(bars, Trade(i, 1, 60, 60, "SP")).entry_minute == i + 1
    fill = e.replay(bars, Trade(i, 1, 5, 10, "SP", entry="stop", offset=3))
    assert (fill.outcome, fill.over, fill.entry_minute) == ("expired", e.EXPIRY, None)
    assert e.net_r(Trade(i, 1, 5, 10, "SP", entry="stop", offset=3), fill) == 0.0
    early = Trade(i, 1, 5, 10, "SP", exit_index=i + 30, entry="stop", offset=3)
    assert (e.replay(bars, early).outcome, e.replay(bars, early).over) == ("expired", i + 30)


def test_a_gap_through_the_level_fills_at_the_open():
    bars, i = _flat(), DAY
    _set(bars, i + 1, 10_009, 10_010, 10_008, 10_010)  # opens past the level of 10_003
    trade = Trade(i, 1, 4, 20, "SP", entry="stop", offset=3)
    fill = e.replay(bars, trade)
    assert (fill.entry_minute, fill.entry) == (i + 1, 10_009)
    _set(bars, i + 1, 9_990, 9_991, 9_980, 9_985)
    fill = e.replay(bars, Trade(i, -1, 4, 20, "SP", entry="stop", offset=3))
    assert (fill.entry, fill.outcome, fill.exit_minute) == (9_990, "stop", i + 2)
    assert fill.exit == 10_000  # the next open is past its stop of 9_994: it leaves there


def test_a_stop_entry_hit_in_its_fill_minute_leaves_at_the_stop_not_the_open():
    bars, i = _flat(), DAY
    _set(bars, i + 1, 9_990, 10_005, 9_985, 9_995)  # the open came before the fill at 10_003
    fill = e.replay(bars, Trade(i, 1, 5, 20, "SP", entry="stop", offset=3))
    assert (fill.outcome, fill.entry, fill.exit) == ("stop", 10_003, 9_998)
    assert e.gross_r(Trade(i, 1, 5, 20, "SP", entry="stop", offset=3), fill) == -1.0


def test_an_intra_minute_stop_fill_needs_the_close_past_the_target():
    bars, i = _flat(), DAY
    _set(bars, i + 1, 10_000, 10_020, 10_000, 10_004)  # fills at 10_003; the high may come first
    trade = Trade(i, 1, 5, 5, "SP", entry="stop", offset=3)
    assert e.replay(bars, trade).outcome == "force_flat"
    _set(bars, i + 1, 10_000, 10_020, 10_000, 10_010)
    fill = e.replay(bars, trade)
    assert (fill.outcome, fill.exit) == ("target", 10_008)


def test_breakeven_and_trail_count_from_the_fill():
    bars, i = _flat(), DAY
    _set(bars, i + 1, 10_010, 10_010, 10_010, 10_010)  # market fill at 10_010
    _set(bars, i + 2, 10_010, 10_016, 10_010, 10_016)  # 6 in profit: stop to 10_010
    _set(bars, i + 3, 10_016, 10_016, 10_009, 10_009)
    fill = e.replay(bars, Trade(i, 1, 8, 40, "SP", breakeven=5, entry="market"))
    assert (fill.outcome, fill.entry, fill.exit) == ("stop", 10_010, 10_010)


def test_entry_slippage_is_one_tick_in_main_hours_and_two_at_night():
    for minute, ticks in ((DAY, 1), (NIGHT, 2)):
        fill = e.Fill("target", 0, minute, 100, p.index(10), 110)
        for entry in ("market", "stop"):
            extra = e.cost_ticks("SP", fill, entry) - e.cost_ticks("SP", fill, "limit")
            assert extra == pytest.approx(ticks * _slip("SP"))
    stopped = e.Fill("stop", 0, NIGHT, 100, NIGHT + 5, 90)
    assert e.cost_ticks("SP", stopped, "market") == pytest.approx(2 * 0.48 + 4)
    extra = e.cost_ticks("6E", stopped, "stop") - e.cost_ticks("6E", stopped, "limit")
    assert extra == pytest.approx(4.0)
    unfilled = e.Fill("expired", e.EXPIRY)
    assert e.cost_ticks("SP", unfilled, "market") == e.cost_ticks("SP", unfilled, "limit")
    trade = Trade(NIGHT, 1, 10, 10, "SP", entry="market")
    plain = Trade(NIGHT, 1, 10, 10, "SP")
    level = round(p.TRADED["SP"].level / p.TRADED["SP"].tick)
    filled = e.Fill("target", 0, NIGHT + 1, level, NIGHT + 9, level + 10)
    assert e.net_r(plain, filled) - e.net_r(trade, filled) == pytest.approx(2 / 10)


def test_entries_are_checked():
    base = {"index": 10, "side": 1, "stop": 5, "target": 5}
    for bad in ({"entry": "moc"}, {"entry": "stop"}, {"offset": 3}, {"entry": "market",
                "offset": 3}, {"entry": "stop", "offset": 0}, {"entry": "stop", "offset": 2.0},
                {"entry": "stop", "offset": True}):
        with pytest.raises(ValueError):
            Trade(**base | bad)
    assert Trade(**base).entry == "limit" and Trade(**base).offset is None
    assert e.DESK_ENTRIES == ("limit",) and set(e.DESK_ENTRIES) < set(e.ENTRIES)


def test_the_limit_entry_plays_exactly_as_engine_one():
    rng = random.Random(20261218)
    markets = list(p.TRADED)
    seen = set()
    for _ in range(4000):
        market = rng.choice(markets)
        steps = np.array([rng.randint(-3, 3) for _ in range(p.MINUTES)]).cumsum() + 20_000
        lo = steps - np.array([rng.randint(0, 3) for _ in range(p.MINUTES)])
        hi = steps + np.array([rng.randint(0, 3) for _ in range(p.MINUTES)])
        opening = np.roll(steps, 1)
        opening[0] = steps[0]
        bars = np.stack([opening, np.maximum(hi, opening), np.minimum(lo, opening), steps,
                         np.array([rng.choice((0, 5, 5, 5)) for _ in range(p.MINUTES)])], axis=1)
        i = rng.randrange(0, p.MINUTES - 2)
        bars[i, 4] = 5
        exit_index = rng.choice([None, None, min(i + rng.randint(2, 300), p.MINUTES - 1)])
        trade = Trade(i, rng.choice((1, -1)), rng.randint(1, 30), rng.randint(1, 40), market,
                      exit_index if exit_index is None or exit_index >= i + 2 else None,
                      rng.choice([None, None, rng.randint(1, 20)]),
                      rng.choice([None, None, rng.randint(1, 20)]))
        new, old = e.replay(bars, trade), _v1_replay(bars, trade)
        assert new == old
        assert e.cost_ticks(market, new, "limit") == _v1_cost(market, new)
        assert e.cost_ticks(market, new, trade.entry) == _v1_cost(market, new)
        seen.add(new.outcome)
    assert seen >= {"target", "stop", "time_exit", "force_flat", "expired", "cutoff"}


# A frozen copy of funnel-engine-1 (commit 7f5994cf), the reference for the test above.
def _v1_replay(bars: np.ndarray, trade: Trade) -> e.Fill:
    """Play ``trade`` forward on one session of one market, (p.MINUTES, 5) ticks and volume."""
    i, long, sign = trade.index, trade.side > 0, trade.side
    if not bars[i, 4]:
        raise ValueError("the decision minute has no trades")
    if i > e.LAST_DECISION:
        return e.Fill("cutoff", i + 1)
    limit = int(bars[i, 3])
    stop = limit - sign * trade.stop
    target = limit + sign * (trade.target if long else min(trade.target, limit - 1))
    leave = e.TIMED_EXIT if trade.exit_index is None else min(trade.exit_index, e.TIMED_EXIT)
    entered: int | None = None
    price = limit
    for k, (opening, high, low, close, volume) in enumerate(bars[i + 1 :].tolist(), start=i + 1):
        if entered is None and k >= e.EXPIRY:
            return e.Fill("expired", e.EXPIRY)
        if entered is None and trade.exit_index is not None and k >= trade.exit_index:
            return e.Fill("expired", k)
        if not volume:
            continue
        price = close
        timed, held = k >= leave, entered is not None
        if held and not timed and (opening - target) * sign > 0:
            return e.Fill("target", k + 1, entered, limit, k, target)
        if entered is None:
            if not (low < limit if long else high > limit):
                continue
            entered = k
            held = (opening - limit) * sign < 0  # filled at the open, so the whole minute counts
        adverse = opening if timed else low if long else high
        if (adverse - stop) * sign <= 0:
            worst = min(opening, stop) if long else max(opening, stop)
            return e.Fill("stop", k + 1, entered, limit, k, worst)
        if timed:
            early = trade.exit_index is not None and trade.exit_index < e.TIMED_EXIT
            return e.Fill("time_exit" if early else "force_flat", k + 1, entered, limit, k, opening)
        best = (high if long else low) if held else close
        if (best - target) * sign > 0:
            return e.Fill("target", k + 1, entered, limit, k, target)
        if trade.trail is not None:
            moved = best - sign * trade.trail
            stop = max(stop, moved) if long else min(stop, moved)
        if trade.breakeven is not None and (best - limit) * sign >= trade.breakeven:
            stop = max(stop, limit) if long else min(stop, limit)
    if entered is None:
        return e.Fill("expired", p.MINUTES)
    # Nothing traded after 14:55: leave at the last price, slipped as at night.
    return e.Fill("force_flat", p.MINUTES, entered, limit, None, price)


def _v1_cost(market: str, fill: e.Fill) -> float:
    """Fees and slippage of a filled trade, in the market's own ticks."""
    traded = p.TRADED[market]
    costed = SPECS[traded.costed]
    fees = 2 * costed.fee / costed.point_usd / traded.tick
    if fill.outcome not in e.SLIPPED:
        return fees
    lo, hi = traded.main
    main = fill.exit_minute is not None and p.index(0, lo) <= fill.exit_minute < p.index(
        0, hi)
    return fees + (1 if main else 2) * costed.tick / traded.tick


def test_the_random_control_keeps_the_entry_and_rescales_its_offset():
    from datetime import date

    from algua.funnel.score import Scorer

    scorer = Scorer(p.synthetic(80))
    seen: list[Trade] = []
    played = scorer.replay

    def watch(i: int, trade: Trade) -> e.Fill:
        seen.append(trade)
        return played(i, trade)

    scorer.replay = watch  # type: ignore[method-assign]

    def rule(day, params):
        return [Trade(p.index(9), 1, max(round(day.adr["GC"] / 4), 1),
                      max(round(day.adr["GC"] / 2), 1), "GC", entry="stop",
                      offset=max(round(day.adr["GC"] / 10), 1))]

    got = scorer.score(rule, {"x": 1}, ("GC",), date.min, date.max)
    assert got.fills and {t.entry for _, t, _ in got.fills} == {"stop"}
    assert all(t.entry == "stop" and t.offset >= 1 for t in seen)
    assert len({t.offset for t in seen}) > len({t.offset for _, t, _ in got.fills})
