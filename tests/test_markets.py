"""The shared data layer: sealed cutoff, fingerprints, cache and the day views (synthetic files)."""

from datetime import UTC, date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from algua.markets import views
from algua.markets.minutes import cutoff, read
from algua.markets.specs import CT, SEALED, SPECS, Window

HEADER = "ts_event,rtype,publisher_id,instrument_id,open,high,low,close,volume,symbol\n"


def _write(folder, start: date, end: date, rows) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    lines = [f"{ts:%Y-%m-%dT%H:%M:%S}.000000000Z,33,1,{i},{px},{px},{px},{px},{vol},ZN.v.0\n"
             for ts, i, px, vol in rows]
    (folder / f"ZN.v.0_ohlcv-1m_{start}_{end}.csv").write_text(HEADER + "".join(lines))


def _utc(*args) -> datetime:
    return datetime(*args, tzinfo=UTC)


def test_read_stops_at_the_cutoff_and_never_opens_later_files(tmp_path):
    folder = tmp_path / "markets-raw" / "ZN"
    edge = cutoff(SEALED).to_pydatetime()
    _write(folder, date(2024, 1, 1), date(2025, 1, 1), [
        (edge - timedelta(minutes=1), 1, 100.0, 5), (edge, 1, 101.0, 5),
        (edge + timedelta(days=3), 1, 102.0, 5)])
    (folder / "ZN.v.0_ohlcv-1m_2025-01-01_2026-01-01.csv").write_text("not a csv at all")
    m = read(tmp_path, "ZN")
    assert list(m.frame["close"]) == [100.0]
    assert [name for name, _ in m.files] == ["ZN.v.0_ohlcv-1m_2024-01-01_2025-01-01.csv"]


def test_read_refuses_a_cutoff_after_the_sealed_start(tmp_path):
    with pytest.raises(ValueError, match="sealed"):
        read(tmp_path, "ZN", SEALED + timedelta(days=1))


def test_cutoff_is_midnight_chicago():
    assert cutoff(date(2024, 11, 26)) == pd.Timestamp("2024-11-26 06:00", tz="UTC")


def test_fingerprint_changes_with_content_and_cache_is_reused(tmp_path):
    folder, cache = tmp_path / "markets-raw" / "ZN", tmp_path / "cache"
    _write(folder, date(2020, 1, 1), date(2021, 1, 1), [(_utc(2020, 3, 2, 15), 1, 100.0, 5)])
    first = read(tmp_path, "ZN", cache=cache)
    again = read(tmp_path, "ZN", cache=cache)
    assert again.fingerprint == first.fingerprint
    assert len(list(cache.glob("*.parquet"))) == 1
    _write(folder, date(2020, 1, 1), date(2021, 1, 1), [(_utc(2020, 3, 2, 15), 1, 100.5, 5)])
    changed = read(tmp_path, "ZN", cache=cache)
    assert changed.fingerprint != first.fingerprint
    assert list(changed.frame["close"]) == [100.5]


def test_missing_folder_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        read(tmp_path, "CL")


def _bars(rows) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=["ts", "instrument_id", "close", "volume"])
    frame["ts"] = pd.to_datetime(frame["ts"], utc=True)
    return views.localize(frame, CT)


def test_daily_close_uses_the_volume_front_and_its_own_previous_close():
    # Chicago is UTC-5 after the 2020-03-08 DST change: 19:00 UTC is 14:00 CT.
    bars = _bars([
        ("2020-03-09 19:00", 1, 100.0, 10), ("2020-03-09 19:59", 1, 101.0, 10),
        ("2020-03-09 19:30", 2, 200.0, 1),
        ("2020-03-10 19:00", 1, 102.0, 1), ("2020-03-10 19:30", 2, 205.0, 50),
        ("2020-03-10 20:30", 2, 999.0, 99),  # 15:30 CT: outside the window
    ])
    out = views.daily_close(bars, 8 * 60 + 30, 15 * 60)
    assert list(out["instrument_id"]) == [1, 2]
    assert list(out["close"]) == [101.0, 205.0]
    assert np.isnan(out["prev_close"].iloc[0]) and out["prev_close"].iloc[1] == 200.0


def test_window_rejects_a_validation_end_after_the_sealed_start():
    with pytest.raises(ValueError):
        Window(sealed=SEALED + timedelta(days=1))
    assert Window().part(date(2024, 1, 2)) == "validation"
    assert Window().part(SEALED) is None


def test_side_cost_is_commission_plus_ticks_over_notional():
    zn = SPECS["ZN"]
    assert zn.side_cost(100.0) == pytest.approx((1.50 / 1000 + 1 / 64) / 100.0)
    assert zn.side_cost(100.0, ticks=0) == pytest.approx(1.50 / 1000 / 100.0)


def test_read_ignores_other_exports_in_the_folder(tmp_path):
    folder = tmp_path / "gold-raw"
    folder.mkdir()
    (folder / "GC.v.0_ohlcv-1m_2020-01-01_2021-01-01.csv").write_text(
        HEADER + "2020-03-02T15:00:00.000000000Z,33,1,5,1600,1600,1600,1600,3,GC.v.0\n")
    (folder / "MGC.v.0_ohlcv-1m_2020-01-01_2021-01-01.csv").write_text("micro gold")
    (folder / "GC.v.0_bbo-1m_2020-01-01_2021-01-01.csv").write_text("quotes")
    m = read(tmp_path, "GC")
    assert [name for name, _ in m.files] == ["GC.v.0_ohlcv-1m_2020-01-01_2021-01-01.csv"]


def test_front_sessions_measure_returns_within_one_contract():
    from algua.markets.daily import front_sessions

    s = pd.to_datetime(["2020-03-02", "2020-03-03", "2020-03-04"])
    rows = pd.DataFrame({
        "session": [s[0], s[1], s[1], s[2]], "instrument_id": [1, 1, 2, 2],
        "open": [100.0, 101.0, 200.0, 204.0], "high": [101.0, 102.0, 202.0, 210.0],
        "low": [99.0, 100.0, 199.0, 203.0], "close": [100.0, 102.0, 200.0, 206.0],
        "volume": [10, 10, 5, 20]})
    out = front_sessions(rows)
    assert list(out["roll"]) == [False, False, True]
    assert out["ret"].tolist() == pytest.approx([0.0, 0.02, 206.0 / 200.0 - 1])
    assert out["close"].tolist() == pytest.approx([100.0, 102.0, 102.0 * 1.03])


def test_a_damaged_cache_file_is_rebuilt_from_the_raw_file(tmp_path):
    folder, cache = tmp_path / "markets-raw" / "ZN", tmp_path / "cache"
    _write(folder, date(2020, 1, 1), date(2021, 1, 1), [(_utc(2020, 3, 2, 15), 1, 100.0, 5)])
    read(tmp_path, "ZN", cache=cache)
    (cached,) = cache.glob("*.parquet")
    cached.write_bytes(b"not parquet")
    assert list(read(tmp_path, "ZN", cache=cache).frame["close"]) == [100.0]
    pd.DataFrame({"ts": [1], "close": [2.0]}).to_parquet(cached)  # wrong columns
    assert list(read(tmp_path, "ZN", cache=cache).frame["close"]) == [100.0]


def test_read_with_no_file_before_the_cutoff_is_an_error(tmp_path):
    folder = tmp_path / "markets-raw" / "ZN"
    _write(folder, date(2020, 1, 1), date(2021, 1, 1), [(_utc(2020, 3, 2, 15), 1, 100.0, 5)])
    with pytest.raises(ValueError, match="no ZN file starts before"):
        read(tmp_path, "ZN", date(2019, 6, 1))
