"""Pre-MES ES minutes enter research history only as labelled, era-bounded proxy snapshots."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from algua.data.es_proxy_history import import_es_proxy, quarterly_contracts
from algua.data.store import DataStore
from algua.futures.continuation_real import LONG_SPLIT, load_sessions

CT = ZoneInfo("America/Chicago")
HEADER = "ts_event,rtype,publisher_id,instrument_id,open,high,low,close,volume,symbol\n"
AS_OF = "2019-06-01T00:00:00Z"


def _rows(day: date, iid: int) -> list[str]:
    start = datetime.combine(day, time(8, 30), CT)
    return [
        f"{(start + timedelta(minutes=i)).isoformat()},33,1,{iid},2000.00,2000.50,1999.75,"
        f"2000.25,9,ES.v.0"
        for i in range(390)
    ]


def _export(tmp_path, days_by_iid: dict[int, tuple[date, ...]], name: str) -> DataStore:
    raw = tmp_path / "raw"
    raw.mkdir(exist_ok=True)
    rows = [r for iid, days in days_by_iid.items() for d in days for r in _rows(d, iid)]
    (raw / name).write_text(HEADER + "\n".join(rows) + "\n")
    return DataStore(tmp_path / "store")


def test_quarterly_contracts_follow_the_mes_roll_rule():
    symbol, expiry, roll = quarterly_contracts(date(2015, 1, 5), date(2015, 2, 1))[0]
    assert (symbol, expiry, roll) == ("MESH2015", date(2015, 3, 20), date(2015, 3, 12))


def test_each_instrument_becomes_its_front_contract_and_loads_only_on_long_history(tmp_path):
    h_days, m_days = (date(2015, 3, 10), date(2015, 3, 11)), (date(2015, 3, 16), date(2015, 3, 17))
    store = _export(tmp_path, {1: h_days, 2: m_days}, "ES.v.0_ohlcv-1m_2015-01-01_2016-01-01.csv")
    records = import_es_proxy(store, tmp_path / "raw", AS_OF)
    assert sorted(r.symbols[0] for r in records) == ["MESH2015", "MESM2015"]
    meta = next(r for r in records if r.symbols[0] == "MESH2015").metadata.source_metadata
    assert meta["normalization"] == "es-proxy-ohlcv-1m/v1" and meta["proxy_of"] == "ES.v.0"

    sessions, _ = load_sessions(store, LONG_SPLIT)
    assert sorted(sessions) == [*h_days, *m_days]
    assert sessions[h_days[0]][0].contract.symbol == "MESH2015"
    assert sessions[m_days[0]][0].contract.symbol == "MESM2015"
    assert load_sessions(store)[0] == {}  # the default MES-only split never sees the proxy


def test_refuses_es_minutes_once_mes_trades(tmp_path):
    store = _export(tmp_path, {1: (date(2019, 5, 6),)}, "ES.v.0_ohlcv-1m_2019-01-01_2019-06-01.csv")
    with pytest.raises(ValueError, match="before MES first traded"):
        import_es_proxy(store, tmp_path / "raw", AS_OF)
