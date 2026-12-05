from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from algua.data.mes_history import import_mes_history
from algua.data.store import DataStore
from algua.futures.continuation_real import SPLIT
from algua.futures.overnight_ideas import (
    DAY_LOSS,
    SIDE_COST,
    Day,
    _index,
    constant,
    daily_prices,
    front_days,
    load,
    simulate,
)

CT = ZoneInfo("America/Chicago")


def _minutes(day: date, start: time, prices: list[float]) -> pd.DataFrame:
    at = datetime.combine(day, start, CT)
    index = pd.DatetimeIndex([at + timedelta(minutes=i) for i in range(len(prices))]).tz_convert(
        "UTC"
    )
    p = np.asarray(prices)
    return pd.DataFrame({"open": p, "high": p + 1, "low": p - 1, "close": p + 0.25}, index=index)


def test_daily_bar_is_0830_open_and_1459_close_and_skips_early_close():
    full = date(2023, 11, 21)
    frame = pd.concat(
        [
            _minutes(full, time(3), [1.0] * 10),  # overnight minutes never set the cash bar
            _minutes(full, time(8, 30), [4500.0 + i for i in range(390)]),
            _minutes(date(2023, 11, 24), time(8, 30), [4600.0] * 210),  # 12:00 CT early close
        ]
    )
    bars = daily_prices(frame)
    assert bars == {full: (4500.0, 4500.0 + 389 + 0.25)}


def test_roll_closes_old_contract_opens_next_and_pays_round_trip():
    entry, last, first = date(2023, 12, 7), date(2023, 12, 8), date(2023, 12, 11)  # Z -> H
    prices = {
        "MESZ2023": {entry: (4590.0, 4600.0), last: (4600.0, 4610.0)},
        "MESH2024": {last: (4650.0, 4660.0), first: (4662.0, 4670.0)},
    }
    days = front_days(prices, SPLIT)
    assert days == [
        Day(entry, "MESZ2023", 4590.0, 4600.0, None),
        Day(last, "MESZ2023", 4600.0, 4610.0, 4660.0),
        Day(first, "MESH2024", 4662.0, 4670.0, None),
    ]
    run = simulate(days, _index(days), constant(1, 1), 0, 3)
    # Buy Z at 4600; on the last Z day sell Z at 4610 and buy H at 4660; sell H at 4670.
    # Four sides in all, and the 50-point Z/H spread is never P&L.
    assert run["pnl"] == pytest.approx([-SIDE_COST, 50 - 2 * SIDE_COST, 50 - SIDE_COST])
    assert run["trades"] == pytest.approx([100 - 4 * SIDE_COST])  # a roll continues the trade
    assert _index(days)[2] == pytest.approx(4610.0 / 4600.0 * 4670.0 / 4660.0)


def test_daily_flatten_fills_at_the_400_dollar_level():
    d0, d1 = date(2023, 11, 21), date(2023, 11, 22)
    days = [Day(d0, "MESZ2023", 4500.0, 4500.0, None), Day(d1, "MESZ2023", 4490.0, 4480.0, None)]
    frame = _minutes(d1, time(8, 30), [4490.0] * 390)
    low = frame["low"].to_numpy().copy()
    low[30] = 4400.0  # a 90-point spike down inside the 09:00 CT minute, which opened at 4490
    mins = {"MESZ2023": (frame.index.asi8, frame["open"].to_numpy(), frame["high"].to_numpy(), low)}
    run = simulate(days, _index(days), constant(1, 1), 0, 2, mins)
    assert run["cuts"] == 1 and run["halted"] is None
    # Flattened at 4500 - 80 points: exactly -$400 of marked loss plus the exit side.
    assert run["pnl"][1] == pytest.approx(-DAY_LOSS - SIDE_COST)
    free = simulate(days, _index(days), constant(1, 1), 0, 2)
    assert free["pnl"][1] == pytest.approx(-20 * 5 - SIDE_COST)


HEADER = "ts_event,rtype,publisher_id,instrument_id,open,high,low,close,volume,symbol\n"


def test_load_never_reads_past_the_sealed_start(tmp_path):
    rows = []
    for day in (date(2024, 11, 21), date(2024, 11, 22), date(2024, 11, 25), date(2024, 11, 26)):
        at = datetime.combine(day, time(8, 30), CT)
        for i in range(390):
            px = f"{5900 + i * 0.25:.2f}"
            stamp = (at + timedelta(minutes=i)).isoformat()
            rows.append(f"{stamp},33,1,1,{px},{px},{px},{px},5,MESZ4")
    path = tmp_path / "mesz4.csv"
    path.write_text(HEADER + "\n".join(rows) + "\n")
    store = DataStore(tmp_path / "store")
    import_mes_history(store, path, "2024-12", "2024-12-01T00:00:00Z")
    days, mins = load(store)
    assert [d.day for d in days] == [date(2024, 11, 21), date(2024, 11, 22), date(2024, 11, 25)]
    cutoff = pd.Timestamp(datetime.combine(SPLIT.sealed_start, time(0), CT)).value
    assert mins["MESZ2024"][0].max() < cutoff
