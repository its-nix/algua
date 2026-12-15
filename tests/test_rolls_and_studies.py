"""Roll calendar against the MES reference rolls, and the study simulators on toy data."""

from csv import DictReader
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from algua.markets import rolls
from algua.markets.events import event_dates
from algua.markets.specs import SPECS, Window
from algua.studies import auction_cycle, opening_range, release_days
from algua.studies.reproduce import compare

REFERENCE = Path(__file__).resolve().parents[1] / "docs" / "contracts"


def _reference_rows():
    for name in ("mes-rolls-2019-2024.csv", "mes-rolls-2025-2026.csv"):
        with (REFERENCE / name).open() as fh:
            yield from DictReader(fh)


@pytest.mark.parametrize("row", list(_reference_rows()), ids=lambda r: r["symbol"])
def test_roll_calendar_matches_the_mes_reference_rolls(row):
    expiry, roll = date.fromisoformat(row["expiry"]), date.fromisoformat(row["roll_date"])
    friday = rolls.third_friday(expiry.year, expiry.month)
    assert expiry in (friday, friday - timedelta(days=1))  # June 2026 expires Thursday (holiday)
    assert rolls.roll_date(friday) == roll
    assert rolls.front_expiry(roll - timedelta(days=1)) == friday
    assert rolls.front_expiry(roll) != friday


def test_label_maps_each_contract_to_one_expiry_by_its_median_date():
    ts = pd.to_datetime(["2015-01-05", "2015-02-02", "2015-03-02", "2015-03-16", "2015-04-01",
                         "2015-05-01"], utc=True)
    frame = pd.DataFrame({"ts": ts, "instrument_id": [7, 7, 7, 8, 8, 8]})
    assert rolls.label(frame) == {7: date(2015, 3, 20), 8: date(2015, 6, 19)}


def test_release_day_position_is_held_from_the_prior_close_and_pays_each_side():
    close = np.array([100.0, 101.0, 103.0, 102.0])
    roll = np.zeros(4, bool)
    gross, cost, trades = release_days.simulate(close, close, roll, {2}, 0, 4)
    assert gross[2] == pytest.approx(103.0 / 101.0 - 1)
    assert gross[[0, 1, 3]].tolist() == [0.0, 0.0, 0.0]
    side = SPECS["MES"].side_cost
    assert cost[1] == pytest.approx(side(100.0)) and cost[2] == pytest.approx(side(101.0))
    assert trades == 1


def test_opening_range_stop_wins_a_minute_that_touches_both():
    candle, both, flat = [100, 101, 99.5, 100.5], [100.5, 200, 90, 100], [100, 100, 100, 100]
    bars = np.array([candle] * 5 + [both] + [flat], float)
    tr = opening_range.trade(bars)
    assert tr is not None and tr.side == 1 and tr.stopped and tr.exit == 99.5


def _orb(first, path, n=30):
    """First five minutes from ``first`` (open, high, low, close), then flat bars along ``path``."""
    o, h, low, c = first
    prices = [*path, *[path[-1]] * (n - len(path))]
    return np.array([[o, h, low, o], *[[o, h, low, c]] * (opening_range.FIRST - 1),
                     *[[p] * 4 for p in prices]], float)


def test_opening_range_side_target_stop_and_close_exits():
    Trade = opening_range.Trade
    green, red = (100, 102, 99, 101), (100, 101, 97, 98)
    assert opening_range.trade(_orb(green, [101, 105, 131])) == Trade(1, 101, 121, 2, False)  # 10R
    assert opening_range.trade(_orb(red, [98, 99, 102])) == Trade(-1, 98, 101, 3, True)
    assert opening_range.trade(_orb(green, [101, 103, 104])) == Trade(1, 101, 104, 2, False)
    assert opening_range.trade(_orb((100, 102, 99, 100), [100])) is None  # a flat candle
    assert opening_range.trade(_orb(green, [98])) is None  # opens beyond the stop
    coin = opening_range.trade(_orb(green, [101, 100]), side=-1)
    assert coin is not None and (coin.side, coin.risk) == (-1, 1.0)  # the stop moves to the high


def test_a_stopped_opening_range_trade_pays_two_sides_and_one_extra_tick():
    spec = SPECS["MNQ"]
    d, r = opening_range.daily([date(2020, 1, 2)], [_orb((100, 102, 99, 101), [101, 99])], spec)
    cost = 2 * (spec.fee / spec.point_usd + spec.tick) + spec.tick
    assert d.gross[0] == pytest.approx(-2 / 101) and d.net[0] == pytest.approx((-2 - cost) / 101)
    assert r[0] == pytest.approx((-2 - cost) / 2)


def _auction(close, prev=None, inst=None):
    days = pd.bdate_range("2020-01-02", periods=len(close)).date
    prev = [close[0], *close[:-1]] if prev is None else prev
    frame = pd.DataFrame({"instrument_id": inst or [1] * len(close), "close": close,
                          "prev_close": prev}, index=days)
    d, pos = auction_cycle.daily(frame, [days[10], date(2020, 1, 4)])  # a Saturday is ignored
    return d, pos


def test_the_auction_cycle_is_short_before_long_after_and_pays_four_sides():
    d, pos = _auction([100.0] * 30)
    assert pos[6:16].tolist() == [-1] * 5 + [1] * 5 and np.abs(pos).sum() == 10
    side = SPECS["ZN"].side_cost(100.0)
    assert d.net.sum() == pytest.approx(-4 * side) and d.gross.sum() == 0  # in, flip (2), out


def test_a_roll_inside_the_auction_cycle_pays_two_more_sides_within_one_contract():
    close = [100.0] * 30
    prev = list(close)
    prev[12] = 99.0  # the incoming contract's own previous close, inside the long leg
    d, _ = _auction(close, prev, [1] * 12 + [2] * 18)
    assert d.gross.sum() == pytest.approx(100 / 99 - 1)
    assert d.net.sum() == pytest.approx(100 / 99 - 1 - 6 * SPECS["ZN"].side_cost(100.0))


def test_the_event_file_has_the_checked_counts():
    releases = event_dates(release_days.RELEASES)
    assert len(releases) == 528 and sum("fomc" in k for k in releases.values()) == 134
    assert all(x.weekday() < 5 for x in releases) and len(event_dates(("auction_10y",))) == 203


def test_true_never_reproduces_the_number_one():
    assert compare({"t": True}, [(("t",), 1.0, 0.0)]) and compare({"t": 1.0}, [(("t",), True, 0.0)])
    assert compare({"t": True}, [(("t",), True, 0.0)]) == []
    assert compare({"t": np.bool_(True)}, [(("t",), True, 0.0)]) == []


def test_the_opening_range_report_covers_both_windows():
    rng = np.random.default_rng(1)
    sessions = {
        date(2018, 1, 1) + timedelta(days=k): _orb(
            (100, 101, 99, 100.5 + rng.choice([-1, 1])), rng.normal(0, 0.5, 60).cumsum() + 100)
        for k in range(400)}
    window = Window(date(2018, 1, 1), date(2018, 10, 1), date(2019, 6, 1))
    out = opening_range.report(sessions, SPECS["MNQ"], window, coins=5)
    assert out["train"]["sessions"] == 273 and out["validation"]["sessions"] == 127
    assert 0 <= out["coin_share_reaching_train_t"] <= 1
