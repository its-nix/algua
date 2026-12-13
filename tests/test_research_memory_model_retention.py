"""Approved temporary worker retention; synthetic ledgers and operative cleanup adapters."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from algua.registry.db import connect
from algua.registry.store import SqliteStrategyRepository
from tests.test_cli_research_memory import (
    _capture,
    _invoke,
    _seed_and_explore,
)
from tests.test_cli_research_memory import cli_memory as cli_memory


def _reference(width=16):
    return {"name": "retention-fixture", "version": 1, "digest": "a" * width,
            "training_as_of": "2020-01-01", "provenance_digest": "b" * width}


def _record(source, *, width=16):
    conn = connect(source)
    try:
        with conn:
            SqliteStrategyRepository(conn).record_run(
                "backtest", "SYNTHETIC_FIXTURE metadata only", components=[_reference(width)])
    finally:
        conn.close()


@pytest.mark.parametrize("width", [16, 64])
def test_public_refs_alone_refuse_cleanup_and_preserve_terminal_outcome(cli_memory, width):
    authority, cycle, worker, source, _ = cli_memory
    _seed_and_explore(worker, source)
    _record(source, width=width)
    result, captured = _capture(worker)
    assert result.exit_code == 0, result.output
    cycle.finish(phase="setup_failed", worker_exit=1,
                 evidence_ref=captured["receipt"]["reference"])
    before = list(authority.iterdump())

    result, refused = _invoke("cleanup-check", worker)

    assert result.exit_code != 0
    assert refused["ok"] is False and refused["code"] == "invalid_input"
    assert "model_references" in refused["error"] and "retain" in refused["error"]
    assert worker.exists() and not (source.parent / "models").exists()
    assert list(authority.iterdump()) == before
    result, shown = _invoke("show")
    assert result.exit_code == 0 and shown["coverage"]["model_bytes_preserved"] is False
    assert shown["evaluations"][-1]["model_refs"] == [_reference(width)]
    attempt = authority.execute("SELECT outcome,reason FROM idea_attempts").fetchone()
    assert tuple(attempt) == ("run_error", "setup_failed:1")


@pytest.mark.parametrize("kind", ["empty", "artifact", "unreadable", "file", "symlink",
                                  "dangling", "fifo", "scratch-alias", "data-alias"])
def test_known_store_or_alias_retains_without_claiming_archived_bytes(cli_memory, kind):
    authority, _, worker, source, _ = cli_memory
    _seed_and_explore(worker, source)
    result, _ = _capture(worker)
    assert result.exit_code == 0, result.output
    store = source.parent / "models"
    if kind in {"empty", "artifact", "unreadable"}:
        store.mkdir()
        if kind == "artifact":
            (store / "opaque.bin").write_bytes(b"SYNTHETIC_FIXTURE unarchived bytes")
        elif kind == "unreadable":
            store.chmod(0)
    elif kind == "file":
        store.write_bytes(b"SYNTHETIC_FIXTURE not a directory")
    elif kind in {"symlink", "dangling"}:
        target = worker.parent / "external-model-fixture"
        if kind == "symlink":
            target.mkdir()
        store.symlink_to(target, target_is_directory=True)
    elif kind == "fifo":
        os.mkfifo(store)
    else:
        original = worker / ".funnel-scratch" if kind == "scratch-alias" else source.parent
        target = worker / "aliased-scratch-fixture"
        original.rename(target)
        original.symlink_to(target, target_is_directory=True)
    before = list(authority.iterdump())

    result, refused = _invoke("cleanup-check", worker)

    assert result.exit_code != 0
    reason = "model_store_unverified" if kind.endswith("alias") else "model_store_present"
    assert refused["ok"] is False and reason in refused["error"]
    assert "retain" in refused["error"] and worker.exists()
    assert list(authority.iterdump()) == before
    result, shown = _invoke("show")
    assert result.exit_code == 0 and shown["coverage"]["model_bytes_preserved"] is False
    assert shown["evaluations"][0]["model_refs"] == []
    if kind == "unreadable":
        store.chmod(0o700)


def test_metadata_inspection_error_refuses_actual_cli(cli_memory, monkeypatch):
    _, _, worker, source, _ = cli_memory
    _seed_and_explore(worker, source)
    assert _capture(worker)[0].exit_code == 0
    original = Path.lstat

    def inaccessible(path, *args, **kwargs):
        if path == source.parent / "models":
            raise PermissionError("SYNTHETIC_FIXTURE metadata unavailable")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "lstat", inaccessible)
    result, payload = _invoke("cleanup-check", worker)
    assert result.exit_code != 0 and "model_store_unverified" in payload["error"]
    assert "metadata unavailable" not in payload["error"] and worker.exists()


def test_model_store_arriving_during_absence_probe_retains(cli_memory, monkeypatch):
    _, _, worker, source, _ = cli_memory
    _seed_and_explore(worker, source)
    assert _capture(worker)[0].exit_code == 0
    store, original = source.parent / "models", Path.lstat
    introduced = []

    def arriving(path, *args, **kwargs):
        if path == store and not introduced:
            introduced.append(True)
            store.mkdir()
            raise FileNotFoundError("SYNTHETIC_FIXTURE concurrent store arrival")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "lstat", arriving)
    result, payload = _invoke("cleanup-check", worker)
    assert introduced and result.exit_code != 0 and worker.exists()
    assert "model_store_unverified" in payload["error"] and store.is_dir()


def test_artifact_free_cleanup_keeps_existing_success_contract(cli_memory):
    authority, _, worker, source, _ = cli_memory
    _seed_and_explore(worker, source)
    assert _capture(worker)[0].exit_code == 0
    before = list(authority.iterdump())
    result, checked = _invoke("cleanup-check", worker)
    assert result.exit_code == 0, result.output
    assert checked == {"ok": True, "research_cycle_id": "fixture-cli-memory",
                       "cleanup_allowed": True}
    assert worker.exists() and not (source.parent / "models").exists()
    assert list(authority.iterdump()) == before


def test_retention_never_resolves_or_reads_a_model(cli_memory, monkeypatch):
    import algua.models as models
    import algua.models.registry as registry

    _, _, worker, source, _ = cli_memory
    _seed_and_explore(worker, source)
    _record(source)
    assert _capture(worker)[0].exit_code == 0

    def forbidden(*args, **kwargs):
        pytest.fail("retention attempted a model API")

    for module in (models, registry):
        for name in ("register", "get_version", "get_version_with_bytes", "load_artifact_bytes"):
            monkeypatch.setattr(module, name, forbidden)
    result, payload = _invoke("cleanup-check", worker)
    assert result.exit_code != 0 and "model_references" in payload["error"]
