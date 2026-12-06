"""Legacy MLflow-archived research memory is copied into the file store, verified, never mutated.

The MLflow store here is a minimal hand-built SQLite fixture with the three tables the importer
reads; no MLflow package is used. Fixture evidence grants no gate authority.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest
from typer.testing import CliRunner

from algua.tracking.research_archive import (
    ArchiveReadError,
    LocalResearchArchive,
    research_archive_root,
)

_EXPERIMENT = "algua-research-memory"


def _payload(cycle: str, **extra) -> dict:
    return {"schema_version": "research-memory/v1", "research_cycle_id": cycle,
            "evidence_mode": "UNVERIFIED_WORKER", "authority": "none",
            "evaluations": [{"kind": "backtest", "metrics": {"total_return_is": -0.1}}], **extra}


def _raw(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, allow_nan=False,
                      separators=(",", ":"), ensure_ascii=False).encode()


class LegacyStore:
    """A minimal MLflow SQLite store: experiments, runs, tags, and file:// artifact dirs."""

    def __init__(self, base: Path) -> None:
        self.db = base / "mlruns.db"
        self.artifacts = base / "mlruns.db.artifacts" / _EXPERIMENT
        with sqlite3.connect(self.db) as conn:
            conn.executescript(
                "CREATE TABLE experiments (experiment_id INTEGER PRIMARY KEY, name TEXT);"
                "CREATE TABLE runs (run_uuid TEXT PRIMARY KEY, experiment_id INTEGER, "
                "artifact_uri TEXT, status TEXT, start_time INTEGER);"
                "CREATE TABLE tags (run_uuid TEXT, key TEXT, value TEXT);")
            conn.execute("INSERT INTO experiments VALUES (0, 'Default')")
            conn.execute("INSERT INTO experiments VALUES (1, ?)", (_EXPERIMENT,))
        conn.close()
        self._order = 0

    def add(self, run_id: str, payload: dict, *, experiment: int = 1, status="FINISHED",
            raw: bytes | None = None, digest: str | None = None, mode="UNVERIFIED_WORKER",
            artifact_uri: str | None = None) -> Path:
        body = _raw(payload) if raw is None else raw
        directory = self.artifacts / run_id / "artifacts"
        directory.mkdir(parents=True)
        (directory / "public-evidence.json").write_bytes(body)
        self._order += 1
        with sqlite3.connect(self.db) as conn:
            conn.execute("INSERT INTO runs VALUES (?,?,?,?,?)", (
                run_id, experiment, artifact_uri or directory.as_uri(), status, self._order))
            for key, value in (("algua_cycle_id", payload["research_cycle_id"]),
                               ("archive_sha256", digest or hashlib.sha256(body).hexdigest()),
                               ("evidence_mode", mode), ("kind", "research_memory")):
                conn.execute("INSERT INTO tags VALUES (?,?,?)", (run_id, key, value))
        conn.close()
        return directory / "public-evidence.json"

    def snapshot(self) -> dict:
        files = [self.db, *sorted(p for p in self.db.parent.rglob("*") if p.is_file())]
        return {str(p): (p.read_bytes(), p.stat().st_mtime_ns) for p in files}


def v1_receipt(run_id: str, payload: dict) -> dict:
    digest = hashlib.sha256(_raw(payload)).hexdigest()
    return {"schema_version": "research-memory-receipt/v1",
            "research_cycle_id": payload["research_cycle_id"],
            "tracking_uri": "sqlite:////legacy/mlruns.db", "run_id": run_id, "sha256": digest,
            "reference": f"mlflow:{run_id}/public-evidence.json#sha256={digest}"}


@pytest.fixture
def legacy(tmp_path):
    (tmp_path / "legacy").mkdir()
    store = LegacyStore(tmp_path / "legacy")
    archive = LocalResearchArchive(research_archive_root(tmp_path / "data"))
    return store, archive


def test_import_copies_verified_cycles_idempotently_and_v1_receipts_read_back(legacy):
    store, archive = legacy
    one, two = _payload("cycle-one"), _payload("cycle-two", worker_exit=3)
    store.add("aaaa1111", one)
    store.add("Legacy_α-2026", two)
    store.add("unrelated", _payload("cycle-unrelated"), experiment=0)
    before = store.snapshot()

    report = archive.import_legacy_mlflow(store.db)

    assert (report["scanned"], report["imported"], report["already_present"],
            report["failed"]) == (2, 2, 0, 0)
    assert [run["status"] for run in report["runs"]] == ["imported", "imported"]
    assert [run["research_cycle_id"] for run in report["runs"]] == ["cycle-one", "cycle-two"]
    assert (archive.root / "cycle-one/public-evidence.json").read_bytes() == _raw(one)
    assert not (archive.root / "cycle-unrelated").exists()
    for run_id, payload in (("aaaa1111", one), ("Legacy_α-2026", two)):
        receipt = v1_receipt(run_id, payload)
        for existing_only in (False, True):
            assert LocalResearchArchive(archive.root, existing_only=existing_only).read(
                receipt) == payload
    stored = {p: p.stat().st_mtime_ns for p in archive.root.rglob("*")}

    again = archive.import_legacy_mlflow(store.db)

    assert (again["imported"], again["already_present"], again["failed"]) == (0, 2, 0)
    assert {p: p.stat().st_mtime_ns for p in archive.root.rglob("*")} == stored
    assert store.snapshot() == before, "the MLflow store or its artifacts were modified"


def test_tampered_artifact_fails_alone_and_others_still_import(legacy):
    store, archive = legacy
    good = _payload("cycle-good")
    store.add("run-bad", _payload("cycle-bad"))
    store.add("run-good", good)
    artifact = store.artifacts / "run-bad/artifacts/public-evidence.json"
    artifact.write_bytes(_raw(_payload("cycle-bad", worker_exit=9)))
    before = store.snapshot()

    report = archive.import_legacy_mlflow(store.db)

    assert (report["imported"], report["failed"]) == (1, 1)
    failed = next(run for run in report["runs"] if run["run_id"] == "run-bad")
    assert failed["status"] == "failed" and "artifact_integrity_mismatch" in failed["error"]
    assert not (archive.root / "cycle-bad").exists()
    assert archive.read(v1_receipt("run-good", good)) == good
    assert store.snapshot() == before


@pytest.mark.parametrize("fault", ["mode", "status", "cycle", "digest-tag", "envelope",
                                   "remote-uri", "relative-uri", "symlink"])
def test_malformed_legacy_runs_fail_without_writing(legacy, tmp_path, fault):
    store, archive = legacy
    payload = _payload("cycle-fault")
    options: dict = {}
    if fault == "mode":
        options["mode"] = "VERIFIED"
    elif fault == "status":
        options["status"] = "FAILED"
    elif fault == "cycle":
        payload = _payload("../escape")
    elif fault == "digest-tag":
        options["digest"] = "A" * 64
    elif fault == "envelope":
        payload = {**payload, "authority": "gate"}
    elif fault == "remote-uri":
        options["artifact_uri"] = "s3://bucket/legacy/artifacts"
    elif fault == "relative-uri":
        options["artifact_uri"] = "file:relative/artifacts"
    artifact = store.add("run-fault", payload, **options)
    if fault == "symlink":
        outside = tmp_path / "outside.json"
        outside.write_bytes(artifact.read_bytes())
        artifact.unlink()
        artifact.symlink_to(outside)

    report = archive.import_legacy_mlflow(store.db)

    assert (report["imported"], report["failed"]) == (0, 1)
    assert report["runs"][0]["status"] == "failed"
    assert not archive.root.exists() or list(archive.root.iterdir()) == []
    assert not (tmp_path / "escape").exists()


def test_pre_existing_different_publication_fails_and_is_kept(legacy):
    store, archive = legacy
    current = _payload("cycle-clash", worker_exit=0)
    legacy_payload = _payload("cycle-clash", worker_exit=1)
    receipt = archive.publish(current)
    store.add("run-clash", legacy_payload)

    report = archive.import_legacy_mlflow(store.db)

    assert (report["imported"], report["already_present"], report["failed"]) == (0, 0, 1)
    assert "immutable" in report["runs"][0]["error"]
    assert archive.read(receipt) == current
    with pytest.raises(ArchiveReadError) as failure:
        archive.read(v1_receipt("run-clash", legacy_payload))
    assert failure.value.reason == "artifact_integrity_mismatch"


def test_dry_run_writes_nothing(legacy):
    store, archive = legacy
    store.add("run-one", _payload("cycle-one"))
    store.add("run-two", _payload("cycle-two"))
    before = store.snapshot()

    report = archive.import_legacy_mlflow(store.db, dry_run=True)

    assert report["dry_run"] is True
    assert (report["scanned"], report["imported"], report["failed"]) == (2, 2, 0)
    assert [run["status"] for run in report["runs"]] == ["would_import", "would_import"]
    assert not archive.root.exists()
    assert store.snapshot() == before


def test_existing_only_archive_cannot_import(legacy):
    store, archive = legacy
    archive.root.mkdir(parents=True)
    store.add("run-one", _payload("cycle-one"))
    reader = LocalResearchArchive(archive.root, existing_only=True)

    report = reader.import_legacy_mlflow(store.db)

    assert (report["imported"], report["failed"]) == (0, 1)
    assert list(archive.root.iterdir()) == []


def test_migrate_archive_cli_reports_and_exits_nonzero_on_failure(legacy, tmp_path, monkeypatch):
    from algua.cli.research_memory_cmd import memory_app
    from algua.config.settings import Settings

    store, archive = legacy
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.setenv("ALGUA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ALGUA_DB_PATH", str(tmp_path / "data/algua.db"))
    payload = _payload("cycle-cli")
    store.add("run-cli", payload)
    runner = CliRunner()

    dry = runner.invoke(memory_app, ["migrate-archive", "--mlflow-db", str(store.db),
                                     "--dry-run"])
    assert dry.exit_code == 0, dry.output
    assert json.loads(dry.stdout)["ok"] is True and not archive.root.exists()

    done = runner.invoke(memory_app, ["migrate-archive", "--mlflow-db", str(store.db)])
    assert done.exit_code == 0, done.output
    assert json.loads(done.stdout)["imported"] == 1
    assert archive.read(v1_receipt("run-cli", payload)) == payload

    (store.artifacts / "run-cli/artifacts/public-evidence.json").write_bytes(b"{}")
    store.add("run-bad", _payload("cycle-cli-bad"))
    (store.artifacts / "run-bad/artifacts/public-evidence.json").write_bytes(b"{}")
    failed = runner.invoke(memory_app, ["migrate-archive", "--mlflow-db", str(store.db)])
    assert failed.exit_code == 1
    body = json.loads(failed.stdout)
    assert body["ok"] is False and body["failed"] == 2
    assert archive.read(v1_receipt("run-cli", payload)) == payload
