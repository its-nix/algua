"""Cross-market minute cache built from invented Databento-shaped files (no licensed data)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd

from algua.futures import cross_market

CT = ZoneInfo("America/Chicago")


def _write(raw, market, rows):
    folder = raw / "markets-raw" / market
    folder.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(rows, columns=["ts_event", "instrument_id", "open", "high", "low",
                                        "close", "volume"])
    frame.to_csv(folder / f"{market}.v.0_ohlcv-1m_2024-01-01_2025-01-01.csv", index=False)


def _row(day, hh, mm, inst, close, vol=10):
    ts = datetime(day.year, day.month, day.day, hh, mm, tzinfo=CT).astimezone(ZoneInfo("UTC"))
    return [ts.isoformat(), inst, close, close, close, close, vol]


def test_build_aligns_minutes_picks_front_and_respects_the_cutoff(tmp_path):
    d1, d2, sealed = date(2024, 11, 22), date(2024, 11, 25), date(2024, 11, 26)
    rows = [
        _row(d1, 7, 0, 1, 99.0), _row(d1, 8, 30, 1, 100.0), _row(d1, 8, 35, 1, 101.0),
        _row(d1, 14, 59, 1, 102.0), _row(d1, 9, 0, 2, 50.0, vol=1),  # back month, less volume
        _row(d2, 8, 31, 1, 103.0),
        _row(sealed, 8, 30, 1, 999.0),  # sealed: never built
    ]
    _write(tmp_path, "ZN", rows)
    out = cross_market.build(tmp_path, tmp_path / "store", sealed)
    assert out == {"ZN": 2}
    paths = cross_market.load(tmp_path / "store", date(2030, 1, 1))
    assert set(paths) == {d1, d2}
    zn = paths[d1]["ZN"]
    assert zn.prior_close == 99.0 and zn.prev_cash_close is None
    assert zn.closes[0] == 100.0 and zn.closes[4] == 100.0 and zn.closes[5] == 101.0
    assert zn.closes[389] == 102.0 and len(zn.closes) == cross_market.CASH
    nxt = paths[d2]["ZN"]
    assert nxt.prev_cash_close == 102.0 and nxt.prior_close is None
    assert pd.isna(nxt.closes[0]) and nxt.closes[1] == 103.0
    assert cross_market.load(tmp_path / "store", d2).keys() == {d1}


def test_load_without_cache_is_empty(tmp_path):
    assert cross_market.load(tmp_path, date(2024, 1, 1)) == {}
    assert set(cross_market.synthetic(3)) == set(cross_market.MARKETS)
    assert all(len(p.closes) == cross_market.CASH for p in cross_market.synthetic(3).values())
