"""Invented feed exports for the same outright and trade date. Real overlap is pending."""

from datetime import date, datetime

import pytest

from algua.data.schema import validate_bars
from algua.data.serve import StoreBackedProvider
from algua.data.store import DataStore
from algua.futures.market import fixture_schedule
from algua.futures.prices import (
    PartitionDates,
    compare_fixtures,
    import_fixture,
    read_decision_bars,
)

DAY = date(2026, 11, 25)
SESSION = fixture_schedule().on(DAY)
AS_OF = datetime.fromisoformat("2026-11-26T00:00Z")
SPLIT = PartitionDates(date(2026, 3, 1), DAY, date(2026, 11, 26), date(2026, 12, 1))
DB_HEADER = "ts_event,rtype,publisher_id,instrument_id,open,high,low,close,volume,symbol\n"
DB = "2026-11-24T17:00:00-06:00,33,1,123,6010.00,6010.50,6009.75,6010.25,17,MESZ6\n"
IB_HEADER = (
    "secType,symbol,exchange,currency,lastTradeDateOrContractMonth,conId,whatToShow,"
    "barSizeSetting,date,open,high,low,close,volume\n"
)
IB = "FUT,MES,CME,USD,20261218,456,TRADES,1 min,1795561200,6010,6010.5,6009.75,6010.25,17\n"


def ingest(tmp_path, source, body, contract=SESSION.contract):
    path = tmp_path / "export.csv"
    path.write_text((DB_HEADER if source == "databento" else IB_HEADER) + body)
    return import_fixture(tmp_path / "prices", path, source, SESSION, contract, AS_OF, SPLIT)


def test_decision_read_only_serves_completed_mes_minutes(tmp_path):
    rows = "".join(DB.replace("2026-11-24T17:00", f"2026-11-25T09:{m}") for m in (29, 30, 31))
    fixture = ingest(tmp_path, "databento", rows)
    store = DataStore(tmp_path / "prices" / "validation")
    provider = StoreBackedProvider(store, fixture.snapshot.snapshot_id)
    earlier, current, following = (bar.start for bar in fixture.bars)
    partial = datetime.fromisoformat("2026-11-25T15:30:01Z")

    raw = provider.get_bars([SESSION.contract.symbol], earlier, partial, "1m")
    assert raw.index.tolist() == [earlier, current]
    for decision_time, expected in (
        (earlier, []),
        (current, [earlier]),
        (partial, [earlier]),
        (datetime.fromisoformat("2026-11-25T09:30:59.999999-06:00"), [earlier]),
        (following, [earlier, current]),
    ):
        bars = read_decision_bars(provider, SESSION.contract, earlier, decision_time)
        validate_bars(bars, timeframe="1m")
        assert bars.index.tolist() == expected
    with pytest.raises(ValueError, match="timezone"):
        read_decision_bars(provider, SESSION.contract, earlier, partial.replace(tzinfo=None))


def test_matched_source_fixtures_and_snapshot_lineage(tmp_path):
    db = ingest(tmp_path, "databento", DB + DB.replace("17:00:", "17:02:"))
    ib = ingest(tmp_path, "ibkr", IB + IB.replace("1795561200", "1795561320"))
    assert db.bars[0].start == ib.bars[0].source_timestamp == SESSION.opens_at
    assert db.bars[0].session.trade_date == DAY
    assert db.bars[0].contract == SESSION.contract
    assert len(db.bars) == 2 and db.bars[1].start.minute == 2
    result = compare_fixtures(db, ib)
    assert result["matched_minutes"] == 2
    assert result["differences"] == result["databento_only"] == result["ibkr_only"] == []
    assert result["real_overlap"] == "pending"
    store = DataStore(tmp_path / "prices" / "validation")
    for data, header, body, instrument in [
        (db, DB_HEADER, DB + DB.replace("17:00:", "17:02:"), "123"),
        (ib, IB_HEADER, IB + IB.replace("1795561200", "1795561320"), "456"),
    ]:
        meta = data.snapshot.metadata.source_metadata
        raw = store.get_snapshot(meta["input_snapshot_id"])
        assert (store.data_dir / raw.data_path).read_bytes() == (header + body).encode()
        assert raw.content_hash == meta["input_sha256"]
        assert meta["instrument_id"] == instrument and meta["partition"] == "validation"
        assert meta["evidence"] == "synthetic_fixture" and meta["normalization"]
        assert store.read_bars(data.snapshot.snapshot_id).shape == (2, 7)
    assert ingest(tmp_path, "ibkr", IB).snapshot == ingest(tmp_path, "ibkr", IB).snapshot


def test_differences_and_missing_minutes(tmp_path):
    db = ingest(tmp_path, "databento", DB + DB.replace("17:00:", "17:01:"))
    ib = ingest(
        tmp_path,
        "ibkr",
        IB.replace("6010.25,17", "6010.5,9") + IB.replace("1795561200", "1795561320"),
    )
    result = compare_fixtures(db, ib)
    assert result["matched_minutes"] == 1
    assert set(result["differences"][0]["fields"]) == {"close", "volume"}
    assert len(result["ibkr_only"]) == len(result["databento_only"]) == 1
    with pytest.raises(ValueError):
        compare_fixtures(db, db)


@pytest.mark.parametrize(
    "source,body",
    [
        ("ibkr", IB.replace("FUT,", "CONTFUT,")),
        ("ibkr", IB.replace("20261218", "20261217")),
        ("ibkr", IB.replace("TRADES", "MIDPOINT")),
        ("ibkr", IB.replace("1 min", "5 mins")),
        ("ibkr", IB.replace("1795561200", "1795561201")),
        ("ibkr", IB.replace("1795561200", "1795561140")),
        ("ibkr", IB.replace("6010.25", "6010.250000000000000001")),
        ("ibkr", IB.replace(",17\n", ",1.5\n")),
        ("ibkr", IB + IB.replace(",17\n", ",22\n")),
        ("ibkr", IB + IB.replace("1795561200", "1795561260").replace(",456,", ",457,")),
        ("databento", DB.replace("MESZ6", "MES.c.0")),
        ("databento", DB.replace("17:00:00", "17:00:00.000000001")),
        ("databento", DB.replace("17:00:00", "16:59:00")),
    ],
)
def test_invalid_input_never_publishes(tmp_path, source, body):
    with pytest.raises(ValueError):
        ingest(tmp_path, source, body)
    assert not list(tmp_path.rglob("manifest.jsonl"))


@pytest.mark.parametrize(
    "plan,label",
    [
        (PartitionDates(DAY, date(2026, 11, 26), date(2026, 11, 27), date(2026, 12, 1)), "train"),
        (SPLIT, "validation"),
        (PartitionDates(date(2026, 1, 1), date(2026, 6, 1), DAY, date(2026, 12, 1)), "sealed"),
    ],
)
def test_partition_by_exchange_date_including_overnight_open(tmp_path, plan, label):
    path = tmp_path / "ib.csv"
    path.write_text(IB_HEADER + IB)
    root = tmp_path / "store"
    fixture = import_fixture(root, path, "ibkr", SESSION, SESSION.contract, AS_OF, plan)
    assert {child.name for child in root.iterdir() if child.is_dir()} == {label}
    records = DataStore(root / label).list_snapshots()
    assert len(records) == 2
    assert all(rec.metadata.source_metadata["partition"] == label for rec in records)
    assert fixture.bars[0].start.date() < DAY


def test_partition_and_availability_boundaries(tmp_path):
    with pytest.raises(ValueError, match="increasing"):
        PartitionDates(DAY, DAY, DAY, DAY)
    with pytest.raises(ValueError, match="outside"):
        SPLIT.partition(SPLIT.end)
    path = tmp_path / "ib.csv"
    path.write_text(IB_HEADER + IB)
    for stamp in [SESSION.opens_at, SESSION.opens_at.replace(tzinfo=None)]:
        with pytest.raises(ValueError):
            import_fixture(tmp_path, path, "ibkr", SESSION, SESSION.contract, stamp, SPLIT)
    assert not list(tmp_path.rglob("manifest.jsonl"))


def test_nonselected_outright_preserved_and_never_paired(tmp_path):
    from algua.futures.market import MESContract

    march = MESContract("MESH2027", date(2027, 3, 19), date(2027, 3, 15))
    db = ingest(tmp_path, "databento", DB.replace("MESZ6", "MESH7"), march)
    ib = ingest(tmp_path, "ibkr", IB)
    assert db.bars[0].contract == march and db.bars[0].session.contract == SESSION.contract
    with pytest.raises(ValueError, match="outright"):
        compare_fixtures(db, ib)


def test_input_revision_and_disjoint_feeds(tmp_path):
    db = ingest(tmp_path, "databento", DB)
    revised = ingest(tmp_path, "databento", DB.replace("6010.00", "6010.0000"))
    assert db.snapshot.snapshot_id != revised.snapshot.snapshot_id
    assert db.snapshot.content_hash == revised.snapshot.content_hash
    ib = ingest(tmp_path, "ibkr", IB.replace("1795561200", "1795561260"))
    report = compare_fixtures(db, ib)
    assert report["matched_minutes"] == 0
    assert report["comparison"] == "no_shared_minutes"
