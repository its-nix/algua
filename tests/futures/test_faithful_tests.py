"""The two preregistered faithful tests: dates, positions, costs and the decision rule."""

from datetime import date, timedelta
from types import SimpleNamespace

import numpy as np
import pytest

from algua.futures import faithful_tests as ft
from algua.futures import overnight_ideas as on
from algua.futures.price_partitions import PartitionDates

SPLIT = PartitionDates(date(2020, 1, 1), date(2020, 3, 1), date(2020, 4, 1), date(2020, 5, 1))


def _weekdays(n: int, start: date = date(2020, 1, 2)) -> list[date]:
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def test_event_file_has_the_checked_counts():
    releases = ft.event_dates(ft.RELEASES)
    fomc = [d for d, kinds in releases.items() if "fomc" in kinds]
    assert len(fomc) == 134 and len(releases) == 528
    assert all(d.weekday() < 5 for d in releases)
    assert len(ft.event_dates(("auction_10y",))) == 203


def test_auction_positions_short_before_long_after():
    days = _weekdays(30)
    pos, missing = ft.auction_positions(days, [days[10], date(2020, 1, 4)])
    assert list(pos[6:11]) == [-1] * 5 and list(pos[11:16]) == [1] * 5
    assert pos[:6].sum() == 0 and pos[16:].sum() == 0
    assert missing == [date(2020, 1, 4)]  # a weekend auction date inside the data is reported


def test_auction_cycle_charges_four_sides_on_flat_prices():
    days = _weekdays(40)
    close = [100.0] * 40
    out = ft.auction_cycle(days, close, close, [days[10]], SPLIT)
    train = out["train"]
    # enter short, flip (two sides), exit: four sides of cost, nothing else.
    assert train["net_return"] == pytest.approx(round(-4 * ft.ZN_SIDE / (ft.ZN_POINT * 100), 4))
    assert train["gross_t"] == 0.0 and train["legs"] == 2


def test_auction_cycle_earns_the_published_shape():
    days = _weekdays(40)
    close = [100.0] * 40
    for i in range(6, 11):
        close[i] = close[i - 1] - 0.1  # prices fall into the auction
    for i in range(11, 40):
        close[i] = close[i - 1] + (0.1 if i < 16 else 0.0)
    prev = [close[0], *close[:-1]]
    out = ft.auction_cycle(days, close, prev, [days[10]], SPLIT)
    assert out["train"]["gross_bp_short_leg"] > 0 and out["train"]["gross_bp_long_leg"] > 0


def test_a_roll_while_holding_pays_two_sides():
    days = _weekdays(40)
    close = [100.0] * 40
    prev = list(close)
    prev[12] = 99.0  # the front contract changed on day 12, inside the long leg
    out = ft.auction_cycle(days, close, prev, [days[10]], SPLIT)
    moved = close[12] / prev[12] - 1
    cost = 6 * ft.ZN_SIDE / (ft.ZN_POINT * 100)
    assert out["train"]["net_return"] == pytest.approx(round(moved - cost, 4))


def test_release_days_hold_from_prior_close_to_event_close():
    days_ = _weekdays(60)
    days = [on.Day(d, "MESH2020", 100.0 + i, 100.5 + i, None) for i, d in enumerate(days_)]
    events = {days_[5]: {"cpi"}, days_[6]: {"fomc"}, days_[20]: {"nfp"}}
    out = ft.release_days(days, events, SPLIT)
    train = out["train"]
    assert train["active_days"] == 3 and train["trades"] == 2  # days 5-6 are held through
    gross = np.mean([days[i].close / days[i - 1].close - 1 for i in (5, 6, 20)])
    assert train["net_bp_per_active_day"] < round(gross * 1e4, 2)  # costs are charged
    cpi = (days[5].close / days[4].close - 1) * 1e4
    assert train["gross_bp_cpi"] == pytest.approx(round(cpi, 2))


def test_a_roll_without_a_next_contract_close_is_a_gap_held_flat():
    d = _weekdays(10)
    old = SimpleNamespace(symbol="MESH2020", roll_date=d[5])
    new = SimpleNamespace(symbol="MESM2020", roll_date=date(2021, 1, 1))
    prices = {"MESH2020": {x: (100.0, 101.0) for x in d[:5]},
              "MESM2020": {x: (110.0, 111.0) for x in d[5:]}}  # no MESM2020 close on d[4]
    days, gaps = ft.front_days(prices, [old, new], SPLIT)
    assert [x.symbol for x in days] == ["MESH2020"] * 5 + ["MESM2020"] * 5
    assert gaps == frozenset({5})
    out = ft.release_days(days, {d[5]: {"cpi"}, d[6]: {"nfp"}}, SPLIT, gaps)
    assert out["train"]["active_days"] == 1 and out["train"]["events_dropped_at_roll_gaps"] == 1


@pytest.mark.parametrize(("t", "val", "want"), [
    (2.70, 0.01, "clears_screen"), (2.69, 0.01, "near_miss"), (1.5, 0.01, "near_miss"),
    (1.49, 0.01, "fail"), (3.5, -0.01, "fail"),
])
def test_decision_rule_is_the_preregistered_one(t, val, want):
    assert ft.verdict(t, val) == want
