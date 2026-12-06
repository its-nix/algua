"""Hash-verified research-worker archive on plain files; never promotion authority.

Each research cycle's public worker evidence is one canonical JSON file, written once:

    <root>/<research_cycle_id>/public-evidence.json        (root = <data_dir>/research-archive)

The receipt binds the cycle id to the file's SHA-256, and every read re-verifies that digest. A
publication is write-once: a second publication with identical bytes is a no-op, and different
bytes are refused. The archive needs no MLflow, server or schema migration, and it survives an
ordinary file-level backup and restore, because receipts carry no absolute path.

Receipt vocabularies:

* ``research-memory-receipt/v2``, reference
  ``archive:<cycle>/public-evidence.json#sha256=<hex>``. Every receipt written now has this form.
* ``research-memory-receipt/v1``, reference
  ``mlflow:<run_id>/public-evidence.json#sha256=<hex>``.
  These were written while the archive lived in an MLflow SQLite store. Checkpoints and
  ``idea_attempts.evidence_ref`` are immutable, so these receipts are never rewritten. They resolve
  to the same file layout once ``research memory migrate-archive`` has copied the artifacts across,
  verifying each digest. The SHA-256 is what binds the evidence; where it was stored does not.

The archive is UNVERIFIED_WORKER evidence. Its digest detects later changes, but it grants no
gate, trial, qualification or investment authority.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
from pathlib import Path
from typing import Any, NoReturn

from algua.tracking.bounded_local_read import LocalReadError, ReadBudget, read_local_file

ARTIFACT = "public-evidence.json"
RECEIPT_V1 = "research-memory-receipt/v1"
RECEIPT_V2 = "research-memory-receipt/v2"
_MAX_BYTES = 16 * 1024 * 1024
_CYCLE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,95}")
_SHA = re.compile(r"[0-9a-f]{64}")
# MLflow 3.16.0, mlflow/utils/validation.py::_RUN_ID_REGEX / _validate_run_id. Kept only to
# validate legacy v1 receipts; no MLflow code is imported.
_RUN_ID = re.compile(r"^[a-zA-Z0-9][\w\-]{0,255}$")


def valid_run_id(value: object) -> bool:
    """The legacy MLflow run-id vocabulary, checked without importing MLflow."""
    return isinstance(value, str) and _RUN_ID.match(value) is not None


def archive_reference(cycle_id: str, sha256: str) -> str:
    return f"archive:{cycle_id}/{ARTIFACT}#sha256={sha256}"


def research_archive_root(data_dir: Path) -> Path:
    """Where the archive lives: next to ``<data_dir>/research-cycles`` checkpoints."""
    return data_dir / "research-archive"


class ArchiveReadError(ValueError):
    def __init__(self, reason: str, message: str) -> None:
        self.reason = reason
        super().__init__(message)


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate archive JSON key")
        value[key] = item
    return value


def _constant(value: str) -> NoReturn:
    raise ValueError("nonfinite archive JSON constant")


def _float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("nonfinite archive JSON number")
    return number


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, allow_nan=False,
                      separators=(",", ":"), ensure_ascii=False).encode()


def _valid_cycle(value: object) -> bool:
    return isinstance(value, str) and _CYCLE.fullmatch(value) is not None


def _decode_envelope(raw: bytes, cycle_id: str) -> dict[str, Any]:
    try:
        payload: dict[str, Any] = json.loads(raw, object_pairs_hook=_object,
                                           parse_constant=_constant, parse_float=_float)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ArchiveReadError("artifact_payload_invalid",
                               "research memory artifact envelope is malformed") from exc
    if (not isinstance(payload, dict) or payload.get("schema_version") != "research-memory/v1"
            or payload.get("research_cycle_id") != cycle_id
            or payload.get("evidence_mode") != "UNVERIFIED_WORKER"
            or payload.get("authority") != "none"):
        raise ArchiveReadError("artifact_payload_invalid",
                               "research memory artifact envelope is malformed")
    return payload


def _receipt_cycle_and_digest(receipt: object) -> tuple[str, str]:
    """Validate a v1 or v2 receipt's exact shape; return its (cycle, sha256)."""
    if not isinstance(receipt, dict):
        raise ArchiveReadError("receipt_invalid", "research memory receipt is malformed")
    cycle, digest = receipt.get("research_cycle_id"), receipt.get("sha256")
    if not _valid_cycle(cycle) or not isinstance(digest, str) or not _SHA.fullmatch(digest):
        raise ArchiveReadError("receipt_invalid", "research memory receipt is malformed")
    assert isinstance(cycle, str)
    version = receipt.get("schema_version")
    if version == RECEIPT_V2:
        ok = (set(receipt) == {"schema_version", "research_cycle_id", "sha256", "reference"}
              and receipt["reference"] == archive_reference(cycle, digest))
    elif version == RECEIPT_V1:
        ok = (set(receipt) == {"schema_version", "research_cycle_id", "tracking_uri", "run_id",
                               "sha256", "reference"}
              and isinstance(receipt["tracking_uri"], str)
              and valid_run_id(receipt["run_id"])
              and receipt["reference"]
              == f"mlflow:{receipt['run_id']}/{ARTIFACT}#sha256={digest}")
    else:
        ok = False
    if not ok:
        raise ArchiveReadError("receipt_invalid", "research memory receipt is malformed")
    return cycle, digest


class LocalResearchArchive:
    """Write-once, digest-verified publication under the caller's existing cycle lock."""

    def __init__(self, root: Path, *, existing_only: bool = False) -> None:
        if type(existing_only) is not bool:
            raise ValueError("existing_only must be a boolean")
        if not isinstance(root, Path):  # a URI string would become a cwd-relative directory
            raise ArchiveReadError("archive_store_unavailable", "archive root must be a Path")
        self.root = root.resolve()
        self.existing_only = existing_only

    def _path(self, cycle_id: str) -> Path:
        if not _valid_cycle(cycle_id):
            raise ValueError("research memory cycle identity is malformed")
        return self.root / cycle_id / ARTIFACT

    def _store(self, cycle_id: str, raw: bytes, digest: str) -> None:
        """Write ``raw`` once at the cycle's path; refuse different bytes already there."""
        if self.existing_only:
            raise ArchiveReadError("archive_store_unavailable",
                                   "existing-only research memory cannot publish")
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("research memory archive digest mismatch")
        path = self._path(cycle_id)
        if path.exists():
            self._require_same(cycle_id, raw)
            return
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o750)
        temp = path.with_name(f".{ARTIFACT}.{os.getpid()}.tmp")
        try:
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o640)
            try:
                os.write(fd, raw)
                os.fsync(fd)
            finally:
                os.close(fd)
            try:
                os.link(temp, path)  # atomic and refuses to replace a concurrent publication
            except FileExistsError:
                self._require_same(cycle_id, raw)
        finally:
            temp.unlink(missing_ok=True)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)

    def _require_same(self, cycle_id: str, raw: bytes) -> None:
        try:
            existing = read_local_file(self._path(cycle_id), root=self.root,
                                       max_bytes=_MAX_BYTES)
        except LocalReadError as exc:
            raise ArchiveReadError(exc.reason, str(exc)) from exc
        if existing != raw:
            raise ValueError("research memory cycle publication is immutable")

    def publish(self, payload: dict[str, Any]) -> dict[str, Any]:
        raw = _canonical(payload)
        if len(raw) > _MAX_BYTES:
            raise ValueError("research memory artifact exceeds its byte bound")
        cycle_id = payload["research_cycle_id"]
        if not _valid_cycle(cycle_id):
            raise ValueError("research memory cycle identity is malformed")
        if (payload.get("evidence_mode") != "UNVERIFIED_WORKER"
                or payload.get("authority") != "none"):
            raise ValueError("research memory archive accepts only non-authoritative evidence")
        digest = hashlib.sha256(raw).hexdigest()
        self._store(cycle_id, raw, digest)
        receipt = {"schema_version": RECEIPT_V2, "research_cycle_id": cycle_id,
                   "sha256": digest, "reference": archive_reference(cycle_id, digest)}
        self.read(receipt)
        return receipt

    def _read_raw(self, cycle_id: str, digest: str, budget: ReadBudget | None) -> bytes:
        if not self.root.is_dir():
            raise ArchiveReadError("archive_store_unavailable",
                                   "research memory archive store is unavailable")
        try:
            return read_local_file(self._path(cycle_id), root=self.root, max_bytes=_MAX_BYTES,
                                   budget=budget, expected_sha256=digest)
        except LocalReadError as exc:
            raise ArchiveReadError(exc.reason, str(exc)) from exc

    def read(self, receipt: dict[str, Any], *, budget: ReadBudget | None = None) -> dict[str, Any]:
        cycle_id, digest = _receipt_cycle_and_digest(receipt)
        return _decode_envelope(self._read_raw(cycle_id, digest, budget), cycle_id)

    def import_legacy_mlflow(self, mlflow_db: Path, *, dry_run: bool = False,
                             artifacts_root: Path | None = None) -> dict[str, Any]:
        """One-shot copy of MLflow-held archives; see ``research_archive_legacy``."""
        from algua.tracking.research_archive_legacy import import_legacy_mlflow

        return import_legacy_mlflow(self, mlflow_db, dry_run=dry_run,
                                    artifacts_root=artifacts_root)
