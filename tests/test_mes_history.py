import hashlib
import json
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest
from typer.testing import CliRunner

from algua.data.mes_history import import_mes_history
from algua.data.schema import validate_bars
from algua.data.serve import StoreBackedProvider
from algua.data.store import DataStore

HEADER = "ts_event,rtype,publisher_id,instrument_id,open,high,low,close,volume,symbol\n"
ROW = "2026-11-25T09:30:00-06:00,33,1,123,6010.00,6010.50,6009.75,6010.25,17,MESZ6\n"
AS_OF = "2026-11-26T00:00:00Z"


def test_cli_snapshot_provenance_and_serving(tmp_path, monkeypatch):
    from algua.cli.main import app

    directory = tmp_path / "store"
    monkeypatch.setenv("ALGUA_DATA_DIR", str(directory))
    path = tmp_path / "export.csv"
    original = (HEADER + ROW.replace("09:30", "09:32") + ROW).encode()
    path.write_bytes(original)
    store = DataStore(directory)
    runner = CliRunner()
    args = [
        "data",
        "import-mes-history",
        "--file",
        str(path),
        "--contract-month",
        "2026-12",
        "--as-of",
        AS_OF,
    ]

    def ingest():
        result = runner.invoke(app, args)
        assert result.exit_code == 0, result.output
        return json.loads(result.stdout)["snapshot"]

    rec = ingest()
    assert ingest() == rec
    assert rec["symbols"] == ["MESZ2026"]
    meta = rec["source_metadata"]
    assert meta["contract_month"] == "2026-12"
    assert meta["instrument_id"] == "123"
    raw = store.get_snapshot(meta["input_snapshot_id"])
    assert meta["input_sha256"] == raw.content_hash == hashlib.sha256(original).hexdigest()
    provider = StoreBackedProvider(store, rec["snapshot_id"])
    bars = provider.get_bars(
        ["MESZ2026"],
        datetime.fromisoformat("2026-11-25T15:30Z"),
        datetime.fromisoformat("2026-11-25T15:32Z"),
        "1m",
    )
    validate_bars(bars, timeframe="1m")
    assert bars.index.tolist() == [datetime.fromisoformat("2026-11-25T15:30Z")]
    assert bars.iloc[0].tolist() == ["MESZ2026", 6010.0, 6010.5, 6009.75, 6010.25, 6010.25, 17.0]
    path.write_bytes(original.replace(b"\n", b"\r\n"))
    revised = ingest()
    assert revised["content_hash"] == rec["content_hash"]
    assert revised["snapshot_id"] != rec["snapshot_id"]
    assert revised["source_metadata"]["input_snapshot_id"] != raw.snapshot_id
    path.unlink()
    assert (directory / raw.data_path).read_bytes() == original
    assert all(r["ok"] for r in store.verify_snapshots())


@pytest.mark.parametrize(
    "before,after",
    [
        ("MESZ6", "MES.c.0"),
        ("MESZ6", "MES"),
        ("MESZ6", "MNQZ6"),
        ("MESZ6", "MESH6"),
        ("2026-11", "2016-11"),
        ("-06:00", ""),
        ("09:30:00", "09:30:01"),
        ("33,", "34,"),
        (",1,123,", ",2,123,"),
        ("6010.50", "6010.00"),
        ("6010.25", "6010.01"),
        ("6010.00", "6010000000000"),
        ("6010.00", "NaN"),
        (",17,", ",-1,"),
        (",17,", ",1.5,"),
        (ROW, ROW + ROW),
        (ROW, ROW + ROW.replace("09:30", "09:31").replace("123,", "124,")),
        (ROW, ""),
    ],
)
def test_invalid_input_publishes_nothing(tmp_path: Path, before, after):
    path = tmp_path / "bad.csv"
    path.write_text(HEADER + ROW.replace(before, after))
    store = DataStore(tmp_path / "store")
    with pytest.raises(ValueError):
        import_mes_history(store, path, "2026-12", AS_OF)
    assert store.list_snapshots() == []


def test_as_of_requires_closed_bar_and_json_error(tmp_path, monkeypatch):
    from algua.cli.main import app

    monkeypatch.setenv("ALGUA_DATA_DIR", str(tmp_path / "store"))
    path = tmp_path / "export.csv"
    path.write_text(HEADER + ROW)
    result = CliRunner().invoke(
        app,
        [
            "data",
            "import-mes-history",
            "--file",
            str(path),
            "--contract-month",
            "2026-12",
            "--as-of",
            "2026-11-25T15:30:59Z",
        ],
    )
    assert result.exit_code != 0
    assert json.loads(result.stdout)["ok"] is False
    assert "as-of" in result.stdout


@pytest.mark.parametrize("damage, error", [
    ("truncated", "unreadable parquet dataset"),
    ("price_edit", "normalized bars content hash mismatch"),
])
def test_cli_reimport_rejects_damaged_normalized_bars(tmp_path, monkeypatch, damage, error):
    from algua.cli.main import app

    directory = tmp_path / "store"
    monkeypatch.setenv("ALGUA_DATA_DIR", str(directory))
    path = tmp_path / "export.csv"
    path.write_text(HEADER + ROW)
    bars = import_mes_history(DataStore(directory), path, "2026-12", AS_OF)
    (partition,) = (directory / bars.data_path).rglob("*.parquet")
    if damage == "truncated":
        partition.write_bytes(b"damaged")
    else:
        persisted = pd.read_parquet(partition)
        persisted[["close", "adj_close"]] = 6010.50
        persisted.to_parquet(partition, index=False)

    result = CliRunner().invoke(
        app,
        [
            "data",
            "import-mes-history",
            "--file",
            str(path),
            "--contract-month",
            "2026-12",
            "--as-of",
            AS_OF,
        ],
    )
    assert result.exit_code != 0
    payload = json.loads(result.stdout)
    assert payload["ok"] is False
    assert error in payload["error"]


def test_retry_after_bars_write_failure_reuses_verified_input(tmp_path, monkeypatch):
    path = tmp_path / "export.csv"
    path.write_text(HEADER + ROW)
    store = DataStore(tmp_path / "store")

    def fail(**kwargs):
        raise OSError("simulated storage failure")

    with monkeypatch.context() as scoped:
        scoped.setattr(store, "ingest_bars", fail)
        with pytest.raises(OSError, match="storage failure"):
            import_mes_history(store, path, "2026-12", AS_OF)
    (raw,) = store.list_snapshots()
    bars = import_mes_history(store, path, "2026-12", AS_OF)
    assert bars.metadata.source_metadata["input_snapshot_id"] == raw.snapshot_id
    assert len(store.list_snapshots()) == 2
    (store.data_dir / raw.data_path).write_text("damaged")
    with pytest.raises(ValueError, match="content hash"):
        import_mes_history(store, path, "2026-12", AS_OF)


def test_overlapping_dated_contracts_keep_outright_prices(tmp_path):
    store = DataStore(tmp_path / "store")
    path = tmp_path / "export.csv"
    path.write_text(HEADER + ROW)
    dec = import_mes_history(store, path, "2026-12", AS_OF)
    path.write_text(
        HEADER
        + ROW.replace("MESZ6", "MESH7")
        .replace("123,", "456,")
        .replace("6010", "6030")
        .replace("6009", "6029")
    )
    mar = import_mes_history(store, path, "2027-03", AS_OF)
    assert dec.symbols == ("MESZ2026",)
    assert mar.symbols == ("MESH2027",)
    first = store.read_bars(dec.snapshot_id)
    second = store.read_bars(mar.snapshot_id)
    assert first.index.equals(second.index)
    assert first["close"].iat[0] == 6010.25
    assert second["close"].iat[0] == 6030.25
