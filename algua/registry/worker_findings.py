"""Research-worker findings, recorded authority-side by the trusted research driver.

A worker reports findings in its run report's trailer. The driver records them here as
``UNVERIFIED_WORKER`` knowledge, after checking that every evidence reference is one the worker
could legitimately have seen: its own cycle's scratch runs, or registry rows that predate its
claim. Authority: none, like every finding.
"""
from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from typing import Any

from algua.registry.findings import _ROW_REF, FindingError, FindingRepository, validate_ref

MAX_WORKER_FINDINGS = 8
# Registry rows a worker may cite are rows its scratch copy inherited from authority. Rows created
# in authority after the cycle was claimed might share an id with a scratch-only row, so they are
# refused. A worker cites its own scratch runs through the archived scratch:<cycle>:runs:<id>
# vocabulary instead.
_INHERITED_TIMESTAMPED = {"negative_results": "created_at", "research_findings": "created_at",
                          "gate_evaluations": "created_at", "runs": "created_at"}


def _instant(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def _worker_ref(conn: sqlite3.Connection, ref: object, *, cycle_id: str,
                claimed_at: datetime) -> str:
    validated = validate_ref(conn, ref)
    if validated.startswith("scratch:"):
        if not validated.startswith(f"scratch:{cycle_id}:runs:"):
            raise FindingError(f"a worker may cite only its own cycle's scratch runs: {ref!r}")
        return validated
    match = _ROW_REF.fullmatch(validated)
    if match is None:
        return validated  # url:/git:/archive: references carry their own binding
    table = match[1]
    if table == "idea_attempts":
        row = conn.execute("SELECT run_stamp FROM idea_attempts WHERE id = ?",
                           (int(match[2]),)).fetchone()
        if row["run_stamp"] != cycle_id and not _created_before(
                conn, "idea_attempts", "claimed_at", int(match[2]), claimed_at):
            raise FindingError(f"attempt reference postdates this cycle: {ref!r}")
    elif table in _INHERITED_TIMESTAMPED and not _created_before(
            conn, table, _INHERITED_TIMESTAMPED[table], int(match[2]), claimed_at):
        raise FindingError(f"{table} reference postdates this cycle's claim, so a scratch id "
                           f"cannot be told apart from it: {ref!r}")
    return validated


def _created_before(conn: sqlite3.Connection, table: str, column: str, row_id: int,
                    cutoff: datetime) -> bool:
    row = conn.execute(f"SELECT {column} FROM {table} WHERE id = ?", (row_id,)).fetchone()
    try:
        return row is not None and row[0] is not None and _instant(str(row[0])) <= cutoff
    except ValueError:
        return False


def record_worker_findings(conn: sqlite3.Connection, *, cycle_id: str,
                           findings: object, archive_ref: str | None) -> dict[str, Any]:
    """Record a research cycle's reported findings as UNVERIFIED_WORKER knowledge.

    Each accepted finding also cites the cycle's archive reference, when one exists. Findings
    are validated one at a time: a malformed finding is refused and reported, and the others are
    still recorded. Retries are idempotent through the content digest.
    """
    attempts = conn.execute(
        "SELECT claimed_at FROM idea_attempts WHERE run_stamp = ?", (cycle_id,)).fetchall()
    if not attempts:
        raise FindingError(f"no claimed attempts for research cycle {cycle_id!r}")
    claimed_at = min(_instant(str(row["claimed_at"])) for row in attempts)
    if archive_ref is not None:
        validate_ref(None, archive_ref)
        if f":{cycle_id}/" not in archive_ref and not archive_ref.startswith("mlflow:"):
            raise FindingError("archive reference does not name this cycle")
    if findings is None:
        findings = []
    if not isinstance(findings, list):
        raise FindingError("trailer findings must be a JSON array")
    repo = FindingRepository(conn)
    report: dict[str, Any] = {"research_cycle_id": cycle_id, "recorded": [], "duplicate": [],
                              "refused": []}
    for index, item in enumerate(findings):
        if index >= MAX_WORKER_FINDINGS:
            report["refused"].append({"index": index, "reason": "max findings per cycle"})
            continue
        try:
            if not isinstance(item, dict):
                raise FindingError("finding must be an object")
            refs = item.get("evidence_refs")
            if not isinstance(refs, list):
                raise FindingError("evidence_refs must be a list")
            cited = [_worker_ref(conn, ref, cycle_id=cycle_id, claimed_at=claimed_at)
                     for ref in refs]
            if archive_ref is not None:
                cited.append(archive_ref)
            tags = item.get("tags", [])
            family = item.get("family")
            if not (isinstance(tags, list) and all(isinstance(t, str) for t in tags)):
                raise FindingError("tags must be a list of strings")
            if family is not None and not isinstance(family, str):
                raise FindingError("family must be a string")
            finding, created = repo.record(
                kind="finding", title=str(item.get("title", "")),
                statement=str(item.get("statement", "")), evidence_refs=cited,
                limitations=str(item.get("limitations", "")), family=family, tags=tags,
                evidence_mode="UNVERIFIED_WORKER", actor="research-worker",
                source=f"research-loop:{cycle_id}")
        except (FindingError, TypeError, ValueError) as exc:
            report["refused"].append({"index": index, "reason": str(exc)[:300]})
            continue
        report["recorded" if created else "duplicate"].append(finding.id)
    return report
