"""The funnel's eight-market minute panel on invented files (no licensed data)."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from algua.funnel import panel as p
from algua.markets import minutes
from algua.markets.specs import GROUPS, SPECS, TRADED

HEADER = "ts_event,rtype,publisher_id,instrument_id,open,high,low,close,volume,symbol\n"
CT = ZoneInfo("America/Chicago")
WINTER, SUMMER = date(2015, 1, 14), date(2015, 7, 15)


def _at(day: date, hour: int, minute: int = 0) -> datetime:
    """The Chicago clock time inside the session that ends on ``day``."""
    on = day - timedelta(days=1) if hour >= 17 else day
    return datetime(on.year, on.month, on.day, hour, minute, tzinfo=CT)


def _write(raw, rows: dict[str, list[tuple]]) -> None:
    """``rows``: market -> (time, contract, price in ticks, volume). Others trade 14:50 only."""
    base = [(_at(d, 14, 50), 5, 1000, 9) for d in {t.date() for t, *_ in rows["SP"]}]
    for key, spec in TRADED.items():
        lines = []
        for ts, inst, ticks, volume in rows.get(key, base):
            price = ticks * spec.tick
            stamp = pd.Timestamp(ts).tz_convert("UTC")
            lines.append(f"{stamp:%Y-%m-%dT%H:%M:%S}.000000000Z,33,1,{inst},"
                         f"{price},{price},{price},{price},{volume},X\n")
        folder = raw / "markets-raw" / spec.full
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{spec.full}.v.0_ohlcv-1m_2015-01-01_2016-01-01.csv").write_text(
            HEADER + "".join(lines))


def _sp(*days: date) -> list[tuple]:
    return [(_at(d, 14, 50), 10, 8000, 9) for d in days]


def _build(tmp_path, rows, through=date(2016, 1, 1)):
    _write(tmp_path / "raw", rows)
    p.build(tmp_path / "raw", tmp_path / "panel", through)
    return p.Panel.load(tmp_path / "panel")


def test_every_market_is_costed_at_its_dearer_contract():
    for key, t in TRADED.items():
        assert SPECS[t.costed].side_cost(1.0) >= SPECS[t.full].side_cost(1.0), key
    assert all(m in TRADED for group in GROUPS.values() for m in group)


def test_panel_places_bars_on_the_chicago_grid(tmp_path):
    assert (p.index(17), p.index(8, 30), p.index(14, 59)) == (0, 930, 1319)
    rows = []
    for d in (WINTER, SUMMER):
        rows += [(_at(d, 17), 10, 8001, 1), (_at(d, 14, 59), 10, 8002, 2),
                 (_at(d, 15), 10, 8003, 3)]
    got = _build(tmp_path, {"SP": rows})
    assert got.days == (WINTER, SUMMER)
    for i in range(2):
        traded = np.flatnonzero(got.bars["SP"][i, :, 4])
        assert traded.tolist() == [0, 1319]
        assert got.bars["SP"][i, [0, 1319], 3].tolist() == [8001, 8002]


def test_untraded_minutes_carry_price_with_zero_volume(tmp_path):
    d2 = WINTER + timedelta(days=1)
    rows = [(_at(WINTER, 9), 10, 8001, 1), (_at(WINTER, 14, 50), 10, 8005, 1),
            (_at(d2, 14, 50), 10, 8010, 1)]
    bars = _build(tmp_path, {"SP": rows}).bars["SP"]
    assert (bars[0, : p.index(9), :] == 0).all()  # no price is known yet
    assert bars[0, p.index(9, 1)].tolist() == [8001, 8001, 8001, 8001, 0]
    assert bars[1, 0].tolist() == [8005, 8005, 8005, 8005, 0]


def test_roll_evening_never_carries_the_old_contract(tmp_path):
    d2 = WINTER + timedelta(days=1)
    gas = [(_at(WINTER, 14, 50), 1, 3000, 1), (_at(d2, 17, 30), 1, 3005, 1),
           (_at(d2, 19), 2, 3100, 1), (_at(d2, 14, 50), 2, 3110, 1)]
    got = _build(tmp_path, {"SP": _sp(WINTER, d2), "NG": gas})
    assert got.contract["NG"].tolist() == [1, 2]
    evening = got.bars["NG"][1, : p.index(19)]
    assert (evening == 0).all()


def test_early_close_drops_the_session_for_every_market(tmp_path):
    d2 = WINTER + timedelta(days=1)
    rows = [*_sp(WINTER), (_at(d2, 12), 10, 8000, 1)]
    got = _build(tmp_path, {"SP": rows, "CL": [(_at(WINTER, 14, 50), 1, 5000, 1),
                                               (_at(d2, 14, 50), 1, 5000, 1)]})
    assert got.days == (WINTER,)


def test_a_market_that_stops_trading_is_absent(tmp_path):
    d2 = WINTER + timedelta(days=1)
    copper = [(_at(WINTER, 14, 10), 1, 5000, 1), (_at(d2, 13, 59), 1, 5000, 1)]
    got = _build(tmp_path, {"SP": _sp(WINTER, d2), "HG": copper})
    assert got.contract["HG"].tolist() == [1, 0] and (got.bars["HG"][1] == 0).all()


def test_panel_never_holds_a_session_past_its_end(tmp_path):
    days = [WINTER + timedelta(days=k) for k in range(3)]
    got = _build(tmp_path, {"SP": _sp(*days)}, through=days[2])
    assert got.days == tuple(days[:2])
    short = p.Panel.load(tmp_path / "panel", end=days[1])
    assert short.days == (days[0],) and all(len(b) == 1 for b in short.bars.values())


def test_off_grid_prices_are_refused(tmp_path):
    with pytest.raises(ValueError, match="tick grid"):
        _build(tmp_path, {"SP": [(_at(WINTER, 14, 50), 10, 8000.4, 1)]})


def test_only_the_judge_user_reads_sealed_files(tmp_path, monkeypatch):
    _write(tmp_path, {"SP": _sp(WINTER)})
    late = date(2026, 11, 26)
    for kwargs in ({}, {"judge": True}):
        with pytest.raises(ValueError, match="sealed"):
            minutes.read(tmp_path, "CL", late, **kwargs)
    for name in ("LOGNAME", "USER", "LNAME", "USERNAME"):  # claiming to be the judge is not enough
        monkeypatch.setenv(name, minutes.JUDGE_USER)
    with pytest.raises(ValueError, match="sealed"):
        minutes.read(tmp_path, "CL", late, judge=True)
    (tmp_path / "panel.json").write_text("{}")
    with pytest.raises(ValueError, match="sealed"):
        p.build(tmp_path, tmp_path, late, judge=True)
    assert (tmp_path / "panel.json").exists()  # a refused build leaves the old panel alone
    monkeypatch.setattr(minutes, "_os_user", lambda: minutes.JUDGE_USER)
    assert len(minutes.read(tmp_path, "CL", late, judge=True).frame) == 1
    with pytest.raises(ValueError, match="sealed"):
        minutes.read(tmp_path, "CL", late)
