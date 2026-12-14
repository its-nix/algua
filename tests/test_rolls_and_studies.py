"""Roll calendar against the MES reference rolls, and the study simulators on toy data."""

from csv import DictReader
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from algua.markets import rolls
from algua.markets.specs import SPECS
from algua.studies import opening_range, release_days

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
