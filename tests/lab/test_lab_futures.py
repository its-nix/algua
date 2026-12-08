import pandas as pd
import pytest

from algua.lab import evaluate as ev
from algua.lab.data import Panel
from algua.lab.futures_data import market_daily

HEADER = "ts_event,rtype,publisher_id,instrument_id,open,high,low,close,volume,symbol\n"


def _bar(ts: str, inst: int, o: float, c: float) -> str:
    return f"{ts},33,1,{inst},{o},{max(o, c)},{min(o, c)},{c},10,CL.v.0\n"


def test_returns_stay_inside_one_contract_and_sealed_rows_are_never_read(tmp_path):
    folder = tmp_path / "markets-raw" / "CL"
    folder.mkdir(parents=True)
    rows = [
        _bar("2024-01-02T14:00:00.000000000Z", 1, 99.0, 100.0),
        _bar("2024-01-03T14:00:00.000000000Z", 1, 100.0, 110.0),
        _bar("2024-01-04T14:00:00.000000000Z", 2, 200.0, 210.0),  # roll: new contract
        _bar("2024-11-25T23:30:00.000000000Z", 2, 800.0, 888.0),  # session ends 11-26: sealed
        _bar("2024-11-27T14:00:00.000000000Z", 2, 900.0, 999.0),  # sealed: dropped on read
    ]
    (folder / "CL.v.0_ohlcv-1m_2024-01-01_2025-01-01.csv").write_text(HEADER + "".join(rows))
    (folder / "CL.v.0_ohlcv-1m_2025-01-01_2026-01-01.csv").write_text("not a csv, never opened")
    daily = market_daily(tmp_path, "CL")
    assert list(daily.index.strftime("%Y-%m-%d")) == ["2024-01-02", "2024-01-03", "2024-01-04"]
    assert daily["ret"].round(6).tolist() == [0.0, 0.1, 0.05]
    assert daily["roll"].tolist() == [False, False, True]
    assert daily["close"].round(6).tolist() == [100.0, 110.0, 115.5]


def test_evening_bars_belong_to_the_next_session(tmp_path):
    folder = tmp_path / "markets-raw" / "CL"
    folder.mkdir(parents=True)
    rows = [_bar("2024-01-02T23:30:00.000000000Z", 1, 50.0, 51.0),  # 17:30 CT Tue -> Wed
            _bar("2024-01-03T20:00:00.000000000Z", 1, 51.0, 52.0)]
    (folder / "CL.v.0_ohlcv-1m_2024-01-01_2025-01-01.csv").write_text(HEADER + "".join(rows))
    daily = market_daily(tmp_path, "CL")
    assert list(daily.index.strftime("%Y-%m-%d")) == ["2024-01-03"]
    assert daily["open"].iloc[0] == pytest.approx(50.0)


def test_position_held_into_a_roll_pays_a_round_trip():
    idx = pd.date_range("2024-01-01", periods=12, freq="D", tz="UTC")
    close = pd.DataFrame({"ES": [100.0 + i for i in range(12)]}, index=idx)
    roll = pd.DataFrame({"ES": [i == 8 for i in range(12)]}, index=idx)
    panel = Panel("futures_1d", open=close, high=close, low=close, close=close,
                  volume=close * 0 + 1, extra={"roll": roll})
    w = ev.clean_weights(panel, pd.DataFrame({"ES": 1.0}, index=idx))
    net = ev.net_returns(panel, w, "close_to_close")
    gross = (close["ES"].shift(-1) / close["ES"] - 1).dropna() * w["ES"]
    diff = (gross - net).dropna().round(10)
    assert diff.iloc[7] == pytest.approx(2 * 3e-4)  # held from day 7's close through the roll
    assert (diff.drop(diff.index[[4, 7]]) == 0).all()  # 4: entry after the liquidity warm-up
