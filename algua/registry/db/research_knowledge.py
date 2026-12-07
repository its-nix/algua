"""Research-knowledge context (v55): ``research_findings`` and ``inspirations``.

``research_findings`` is the synthesized layer of research memory, operated by
``algua/registry/findings.py``. Raw results stay where they already live: ``runs``,
``gate_evaluations``, ``idea_attempts``, ``negative_results`` and the hash-verified research
archive. A finding is a claim *about* those records, so it must name the evidence it rests on
(``evidence_refs``, a non-empty JSON array of typed references) and its ``limitations``. Rows are
append-only. A correction is a new row whose ``supersedes_id`` points at the row it replaces. The
table is ADVISORY: no gate, holdout, breadth, qualification or trading path reads it.

``inspirations`` is the forage → leap source queue (spec 2026-09-08 §4/§5), operated by
``algua/registry/inspirations.py``. Before v55 each note existed only as a gitignored Markdown
file in the vault. ``status`` is the only mutable column, moving fresh → used → exhausted. Which
ideas leapt from a note is derived from ``idea_inspirations``, so it is not stored twice.
"""
from __future__ import annotations

SCHEMA = """
CREATE TABLE IF NOT EXISTS research_findings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at      TEXT NOT NULL,
    kind            TEXT NOT NULL CHECK (kind IN ('finding', 'report', 'note')),
    title           TEXT NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 200),
    statement       TEXT NOT NULL CHECK (length(trim(statement)) > 0),
    family          TEXT,
    tags            TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(tags)),
    evidence_refs   TEXT NOT NULL CHECK (json_valid(evidence_refs)
                        AND json_type(evidence_refs) = 'array'
                        AND json_array_length(evidence_refs) > 0),
    limitations     TEXT NOT NULL CHECK (length(trim(limitations)) > 0),
    evidence_mode   TEXT NOT NULL
        CHECK (evidence_mode IN ('UNVERIFIED_WORKER', 'AGENT_SYNTHESIS', 'HUMAN')),
    actor           TEXT NOT NULL,
    source          TEXT NOT NULL,
    supersedes_id   INTEGER REFERENCES research_findings(id),
    content_sha256  TEXT NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS ix_research_findings_family ON research_findings(family);
CREATE INDEX IF NOT EXISTS ix_research_findings_supersedes ON research_findings(supersedes_id);
CREATE TRIGGER IF NOT EXISTS research_findings_append_only_update
BEFORE UPDATE ON research_findings
BEGIN SELECT RAISE(ABORT, 'research_findings is append-only'); END;
CREATE TRIGGER IF NOT EXISTS research_findings_append_only_delete
BEFORE DELETE ON research_findings
BEGIN SELECT RAISE(ABORT, 'research_findings is append-only'); END;

CREATE TABLE IF NOT EXISTS inspirations (
    id               TEXT PRIMARY KEY,
    status           TEXT NOT NULL CHECK (status IN ('fresh', 'used', 'exhausted')),
    source_kind      TEXT NOT NULL,
    category         TEXT NOT NULL,
    venue            TEXT NOT NULL,
    obscurity        TEXT NOT NULL,
    source_url       TEXT NOT NULL,
    frontmatter_json TEXT NOT NULL CHECK (json_valid(frontmatter_json)),
    body             TEXT NOT NULL,
    accepted_at      TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_inspirations_status ON inspirations(status);
"""
