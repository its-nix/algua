"""One-shot migration of research-memory archives that were published into MLflow.

Reads the MLflow SQLite metadata read-only with the standard library, so the MLflow package is
not needed, and copies each verified artifact into the file archive. Remove this module once
every deployment has migrated and its MLflow store has been retired.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from algua.tracking.bounded_local_read import LocalReadError, read_local_file
from algua.tracking.research_archive import (
    _MAX_BYTES,
    _SHA,
    ARTIFACT,
    ArchiveReadError,
    LocalResearchArchive,
    _decode_envelope,
    _valid_cycle,
)

_LEGACY_EXPERIMENT = "algua-research-memory"


def import_legacy_mlflow(archive: LocalResearchArchive, mlflow_db: Path, *,
                         dry_run: bool = False,
                         artifacts_root: Path | None = None) -> dict[str, Any]:
    """Copy every legacy MLflow-archived cycle into ``archive``, verifying each digest.

    The MLflow store is never modified. Idempotent: a cycle whose identical bytes are already
    present counts as ``already_present``. Any digest, envelope or location anomaly is reported
    per run and blocks nothing else.

    ``artifacts_root`` relocates a copied or restored store whose recorded absolute artifact
    paths no longer exist: ``<experiment>/<run_id>/artifacts`` is resolved under it instead.
    The SHA-256 check is unchanged, so relocation cannot substitute different bytes.
    """
    report: dict[str, Any] = {"mlflow_db": str(Path(mlflow_db).absolute()),
                              "archive_root": str(archive.root), "dry_run": dry_run,
                              "scanned": 0, "imported": 0, "already_present": 0,
                              "failed": 0, "runs": []}
    uri = f"file:{Path(mlflow_db).absolute()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        rows = conn.execute(
            "SELECT r.run_uuid, r.artifact_uri, r.status FROM runs r "
            "JOIN experiments e ON e.experiment_id = r.experiment_id "
            "WHERE e.name = ? ORDER BY r.start_time, r.run_uuid",
            (_LEGACY_EXPERIMENT,)).fetchall()
        for run_id, artifact_uri, status in rows:
            tags = dict(conn.execute(
                "SELECT key, value FROM tags WHERE run_uuid = ? AND key IN "
                "('algua_cycle_id', 'archive_sha256', 'evidence_mode')", (run_id,)))
            report["scanned"] += 1
            entry = {"run_id": run_id, "research_cycle_id": tags.get("algua_cycle_id"),
                     "sha256": tags.get("archive_sha256"), "status": None}
            try:
                entry["status"] = _import_one(archive, run_id, artifact_uri, status, tags,
                                              dry_run=dry_run, artifacts_root=artifacts_root)
            except (ArchiveReadError, ValueError, OSError) as exc:
                entry["status"], entry["error"] = "failed", str(exc)
            key = "imported" if entry["status"] in ("imported", "would_import") else (
                entry["status"])
            report[key] = report.get(key, 0) + 1
            report["runs"].append(entry)
    finally:
        conn.close()
    return report


def _import_one(archive: LocalResearchArchive, run_id: str, artifact_uri: object,
                status: object, tags: dict[str, str], *, dry_run: bool,
                artifacts_root: Path | None = None) -> str:
    cycle_id, digest = tags.get("algua_cycle_id"), tags.get("archive_sha256")
    if (tags.get("evidence_mode") != "UNVERIFIED_WORKER" or not _valid_cycle(cycle_id)
            or not isinstance(digest, str) or not _SHA.fullmatch(digest)
            or status not in ("RUNNING", "FINISHED")):
        raise ValueError("legacy run is not a well-formed research-memory publication")
    assert isinstance(cycle_id, str)
    if not isinstance(artifact_uri, str):
        raise ValueError("legacy artifact location is unsupported")
    parts = urlsplit(artifact_uri)
    source_dir = Path(unquote(parts.path))
    if parts.scheme != "file" or parts.netloc or parts.query or parts.fragment or (
            not source_dir.is_absolute()):
        raise ValueError("legacy artifact location is unsupported")
    if artifacts_root is not None:
        experiment, run_dir, leaf = source_dir.parts[-3:]
        if run_dir != run_id or leaf != "artifacts":
            raise ValueError("legacy artifact location does not name its run")
        source_dir = Path(artifacts_root).absolute() / experiment / run_dir / leaf
    try:
        raw = read_local_file(source_dir / ARTIFACT, root=source_dir, max_bytes=_MAX_BYTES,
                              expected_sha256=digest)
    except LocalReadError as exc:
        raise ValueError(f"legacy artifact unreadable: {exc.reason}") from exc
    _decode_envelope(raw, cycle_id)
    if archive._path(cycle_id).exists():
        archive._require_same(cycle_id, raw)
        return "already_present"
    if dry_run:
        return "would_import"
    archive._store(cycle_id, raw, digest)
    return "imported"
