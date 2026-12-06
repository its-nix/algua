"""Synthesized research findings (v55 ``research_findings``): advisory, append-only knowledge.

A finding is a claim *about* raw records. It is not itself one. So it must cite typed evidence
references and state its limitations. Raw results stay in their own tables (``runs``,
``gate_evaluations``, ``idea_attempts``, ``negative_results``) and in the hash-verified research
archive. Corrections append a new row with ``supersedes_id``. Nothing is edited in place.

Authority: none. No gate, holdout, breadth, qualification, deployment or trading path reads this
table, and a finding never changes a lifecycle stage. ``evidence_mode`` records who synthesized
it: ``UNVERIFIED_WORKER`` (a research worker's report, recorded by the trusted driver),
``AGENT_SYNTHESIS`` (an agent at the CLI) or ``HUMAN``.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

KINDS = frozenset({"finding", "report", "note"})
EVIDENCE_MODES = frozenset({"UNVERIFIED_WORKER", "AGENT_SYNTHESIS", "HUMAN"})
MAX_STATEMENT_CHARS = 20_000
MAX_LIMITATIONS_CHARS = 4_000
MAX_REFS = 64

# Registry-backed references must name a row that exists when the finding is written.
_ROW_REFS: dict[str, tuple[str, str]] = {
    "ideas": ("ideas", "id"),
    "idea_attempts": ("idea_attempts", "id"),
    "negative_results": ("negative_results", "id"),
    "gate_evaluations": ("gate_evaluations", "id"),
    "runs": ("runs", "id"),
    "research_findings": ("research_findings", "id"),
    "strategies": ("strategies", "name"),
    "inspirations": ("inspirations", "id"),
}
_CYCLE = r"[A-Za-z0-9][A-Za-z0-9_-]{0,95}"
# Off-registry references are shape-checked. Their content is bound elsewhere: an archive
# reference by its SHA-256, a git reference by its commit.
_SHAPE_REFS = (
    re.compile(rf"(?:archive:{_CYCLE}|mlflow:[A-Za-z0-9][\w-]{{0,255}})"
               r"/public-evidence\.json#sha256=[0-9a-f]{64}"),
    re.compile(rf"scratch:{_CYCLE}:runs:[1-9][0-9]*"),
    re.compile(r"git:[A-Za-z0-9._/-]{1,300}@[0-9a-f]{7,64}"),
    re.compile(r"url:https?://[^\s]{1,2000}"),
)
_ROW_REF = re.compile(r"([a-z_]+):(.{1,200})", re.DOTALL)


class FindingError(ValueError):
    """A finding was refused: missing evidence or limitations, or an unknown reference."""


def validate_ref(conn: sqlite3.Connection | None, ref: object) -> str:
    """Return ``ref`` if it is a well-formed reference to existing evidence, else raise."""
    if not isinstance(ref, str) or not ref or len(ref) > 2100:
        raise FindingError(f"evidence reference must be a non-empty string: {ref!r}")
    if any(pattern.fullmatch(ref) for pattern in _SHAPE_REFS):
        return ref
    match = _ROW_REF.fullmatch(ref)
    if match is None or match[1] not in _ROW_REFS:
        raise FindingError(
            f"unknown evidence reference {ref!r}; use one of "
            f"{', '.join(sorted(_ROW_REFS))}:<id>, archive:<cycle>/public-evidence.json#sha256=…, "
            "scratch:<cycle>:runs:<id>, git:<path>@<commit> or url:<http(s) url>")
    table, column = _ROW_REFS[match[1]]
    key: object = match[2]
    if column == "id" and table != "inspirations":
        if not match[2].isdigit() or int(match[2]) < 1:
            raise FindingError(f"evidence reference id must be a positive integer: {ref!r}")
        key = int(match[2])
    if conn is not None and conn.execute(
            f"SELECT 1 FROM {table} WHERE {column} = ? LIMIT 1", (key,)).fetchone() is None:
        raise FindingError(f"evidence reference names no existing record: {ref!r}")
    return ref


@dataclass(frozen=True)
class Finding:
    id: int
    created_at: str
    kind: str
    title: str
    statement: str
    family: str | None
    tags: list[str]
    evidence_refs: list[str]
    limitations: str
    evidence_mode: str
    actor: str
    source: str
    supersedes_id: int | None
    superseded_by: int | None
    content_sha256: str

    def to_dict(self) -> dict[str, Any]:
        return {**self.__dict__, "current": self.superseded_by is None, "authority": "none"}


def _row(row: sqlite3.Row, superseded_by: int | None) -> Finding:
    return Finding(
        id=row["id"], created_at=row["created_at"], kind=row["kind"], title=row["title"],
        statement=row["statement"], family=row["family"], tags=json.loads(row["tags"]),
        evidence_refs=json.loads(row["evidence_refs"]), limitations=row["limitations"],
        evidence_mode=row["evidence_mode"], actor=row["actor"], source=row["source"],
        supersedes_id=row["supersedes_id"], superseded_by=superseded_by,
        content_sha256=row["content_sha256"])


def content_digest(*, kind: str, title: str, statement: str, family: str | None,
                   evidence_refs: list[str], limitations: str,
                   supersedes_id: int | None) -> str:
    """Identity of a finding's content. Recording the same content twice is a no-op."""
    body = json.dumps({"kind": kind, "title": title.strip(), "statement": statement.strip(),
                       "family": family, "evidence_refs": sorted(evidence_refs),
                       "limitations": limitations.strip(), "supersedes_id": supersedes_id},
                      sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(body.encode()).hexdigest()


class FindingRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def record(self, *, kind: str, title: str, statement: str, evidence_refs: list[str],
               limitations: str, evidence_mode: str, actor: str, source: str,
               family: str | None = None, tags: list[str] | None = None,
               supersedes_id: int | None = None,
               created_at: str | None = None) -> tuple[Finding, bool]:
        """Append a finding. Returns ``(finding, created)``.

        ``created`` is False when identical content already exists (idempotent retry).
        Refuses an entry with no evidence or limitations, an unknown reference, or a
        supersession of a missing or already-superseded row.
        """
        if kind not in KINDS:
            raise FindingError(f"kind must be one of {sorted(KINDS)}")
        if evidence_mode not in EVIDENCE_MODES:
            raise FindingError(f"evidence_mode must be one of {sorted(EVIDENCE_MODES)}")
        if not title.strip() or len(title.strip()) > 200:
            raise FindingError("title must be 1-200 characters")
        if not statement.strip() or len(statement) > MAX_STATEMENT_CHARS:
            raise FindingError(f"statement must be 1-{MAX_STATEMENT_CHARS} characters")
        if not limitations.strip() or len(limitations) > MAX_LIMITATIONS_CHARS:
            raise FindingError("every finding must state its limitations "
                               f"(1-{MAX_LIMITATIONS_CHARS} characters)")
        refs = list(dict.fromkeys(evidence_refs))
        if not refs or len(refs) > MAX_REFS:
            raise FindingError(f"every finding must cite 1-{MAX_REFS} evidence references")
        for ref in refs:
            validate_ref(self.conn, ref)
        if supersedes_id is not None:
            target = self.get(supersedes_id)
            if target.superseded_by is not None:
                raise FindingError(f"research_findings:{supersedes_id} is already superseded by "
                                   f"research_findings:{target.superseded_by}")
        digest = content_digest(kind=kind, title=title, statement=statement, family=family,
                                evidence_refs=refs, limitations=limitations,
                                supersedes_id=supersedes_id)
        existing = self.conn.execute(
            "SELECT id FROM research_findings WHERE content_sha256 = ?", (digest,)).fetchone()
        if existing is not None:
            return self.get(existing["id"]), False
        cursor = self.conn.execute(
            "INSERT INTO research_findings (created_at, kind, title, statement, family, tags,"
            " evidence_refs, limitations, evidence_mode, actor, source, supersedes_id,"
            " content_sha256) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (created_at or datetime.now(UTC).isoformat(timespec="seconds"), kind, title.strip(),
             statement.strip(), family, json.dumps(sorted(set(tags or []))), json.dumps(refs),
             limitations.strip(), evidence_mode, actor, source, supersedes_id, digest))
        self.conn.commit()
        assert cursor.lastrowid is not None
        return self.get(cursor.lastrowid), True

    def _superseded_by(self, finding_id: int) -> int | None:
        row = self.conn.execute(
            "SELECT id FROM research_findings WHERE supersedes_id = ? ORDER BY id LIMIT 1",
            (finding_id,)).fetchone()
        return None if row is None else int(row["id"])

    def get(self, finding_id: int) -> Finding:
        row = self.conn.execute("SELECT * FROM research_findings WHERE id = ?",
                                (finding_id,)).fetchone()
        if row is None:
            raise FindingError(f"no research finding with id {finding_id}")
        return _row(row, self._superseded_by(finding_id))

    def list(self, *, family: str | None = None, kind: str | None = None,
             include_superseded: bool = False, limit: int = 50) -> list[Finding]:
        sql = ("SELECT f.*, (SELECT MIN(s.id) FROM research_findings s"
               " WHERE s.supersedes_id = f.id) AS superseded_by FROM research_findings f"
               " WHERE 1=1")
        params: list[Any] = []
        if family is not None:
            sql += " AND f.family = ?"
            params.append(family)
        if kind is not None:
            sql += " AND f.kind = ?"
            params.append(kind)
        if not include_superseded:
            sql += (" AND NOT EXISTS (SELECT 1 FROM research_findings s"
                    " WHERE s.supersedes_id = f.id)")
        sql += " ORDER BY f.id DESC LIMIT ?"
        params.append(limit)
        return [_row(row, row["superseded_by"]) for row in self.conn.execute(sql, params)]
