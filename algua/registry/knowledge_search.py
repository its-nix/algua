"""Unified research-knowledge retrieval over the registry, using SQLite FTS5.

There is one retrieval interface for every kind of research memory: hypotheses (``ideas``),
attempt outcomes (``idea_attempts``), failed hypotheses (``negative_results``), strategies, gate
verdicts, synthesized findings and reports (``research_findings``) and source inspirations.

Design: the index is built per query, in SQLite's TEMP schema, from the authoritative tables.
Nothing is persisted, so there is no derived index to keep in sync, no triggers on protected
tables and no extra migration. At the current scale (thousands of rows) a build costs
milliseconds. If the corpus ever reaches the hundreds of thousands, a persisted external-content
FTS table is the measured next step; embeddings are not needed for that.

Every hit carries its typed reference (``<table>:<id>``), which is the same vocabulary
``research_findings.evidence_refs`` cites. A hit is advisory evidence, never authority.
"""
from __future__ import annotations

import re
import sqlite3
from typing import Any

from algua.research.idea_dedup import signature

#: Hit kinds, each tagged with the authority level of its source table.
KIND_AUTHORITY = {
    "idea": "operational",          # the hypothesis pool
    "attempt": "operational",       # per-idea outcomes reported by research cycles
    "negative_result": "advisory",  # failed / rejected hypotheses
    "strategy": "lifecycle",        # registry lifecycle record
    "gate": "authoritative_record", # gate verdict (read-only view of gate_evaluations)
    "finding": "advisory",
    "report": "advisory",
    "note": "advisory",
    "inspiration": "advisory",
}
KINDS = frozenset(KIND_AUTHORITY)
MAX_LIMIT = 100
_WORD = re.compile(r"[^\W_]{2,}", re.UNICODE)

# One SELECT per source: (ref, kind, title, body, family, status, created_at). Each is guarded,
# so a database that predates a table (a read-only snapshot of an older schema) still searches
# the rest.
_SOURCES: dict[str, str] = {
    "ideas": """
        SELECT 'ideas:' || id, 'idea', title,
               coalesce(hypothesis,'') || ' ' || coalesce(falsification,'') || ' ' ||
               coalesce(tags,'') || ' ' || coalesce(category,'') || ' ' ||
               coalesce(source_note,'') || ' ' || coalesce(parked_reason,''),
               family, status, created_at FROM ideas""",
    "idea_attempts": """
        SELECT 'idea_attempts:' || a.id, 'attempt', coalesce(i.title,'idea ' || a.idea_id),
               coalesce(a.outcome,'') || ' ' || coalesce(a.reason,'') || ' ' ||
               coalesce(a.strategy_name,''),
               i.family, coalesce(a.outcome, 'unfinished'), coalesce(a.outcome_at, a.claimed_at)
        FROM idea_attempts a LEFT JOIN ideas i ON i.id = a.idea_id""",
    "negative_results": """
        SELECT 'negative_results:' || id, 'negative_result',
               coalesce(strategy_name, kind) || ' — ' || verdict,
               reason || ' ' || coalesce(hypothesis,'') || ' ' || coalesce(tags,''),
               NULL, kind, created_at FROM negative_results""",
    "strategies": """
        SELECT 'strategies:' || name, 'strategy', name,
               coalesce(description,'') || ' ' || coalesce(tags,'') || ' ' ||
               coalesce(hypothesis_status,''),
               family, stage, created_at FROM strategies""",
    "gate_evaluations": """
        SELECT 'gate_evaluations:' || g.id, 'gate', s.name || ' gate ' ||
               CASE g.passed WHEN 1 THEN 'passed' ELSE 'failed' END,
               s.name || ' ' || coalesce(s.description,'') || ' ' ||
               coalesce(g.universe_name,'') || ' ' || coalesce(g.snapshot_id,''),
               s.family, CASE g.passed WHEN 1 THEN 'passed' ELSE 'failed' END, g.created_at
        FROM gate_evaluations g JOIN strategies s ON s.id = g.strategy_id""",
    "research_findings": """
        SELECT 'research_findings:' || f.id, f.kind, f.title,
               f.statement || ' ' || f.limitations || ' ' || f.tags,
               f.family,
               CASE WHEN EXISTS (SELECT 1 FROM research_findings s WHERE s.supersedes_id = f.id)
                    THEN 'superseded' ELSE 'current' END, f.created_at
        FROM research_findings f""",
    "inspirations": """
        SELECT 'inspirations:' || id, 'inspiration', id,
               coalesce(json_extract(frontmatter_json,'$.mechanism'),'') || ' ' ||
               category || ' ' || venue || ' ' || body,
               NULL, status, accepted_at FROM inspirations""",
}


def _tables(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM main.sqlite_master WHERE type='table'")}


def _build_index(conn: sqlite3.Connection) -> None:
    conn.execute("DROP TABLE IF EXISTS temp.knowledge_fts")
    conn.execute(
        "CREATE VIRTUAL TABLE temp.knowledge_fts USING fts5("
        "ref UNINDEXED, kind UNINDEXED, title, body, family UNINDEXED, status UNINDEXED,"
        " created_at UNINDEXED, tokenize='porter unicode61 remove_diacritics 2')")
    present = _tables(conn)
    for table, select in _SOURCES.items():
        if table in present and (table != "gate_evaluations" or "strategies" in present):
            conn.execute(f"INSERT INTO temp.knowledge_fts {select}")


def match_expression(query: str, *, all_terms: bool = False) -> str | None:
    """Turn free text into a safe FTS5 MATCH expression. No FTS syntax passes through."""
    words = list(dict.fromkeys(w.lower() for w in _WORD.findall(query)))[:32]
    if not words:
        return None
    return (" AND " if all_terms else " OR ").join(f'"{w}"' for w in words)


def search(conn: sqlite3.Connection, query: str, *, kinds: set[str] | None = None,
           family: str | None = None, limit: int = 20, all_terms: bool = False,
           include_superseded: bool = False) -> list[dict[str, Any]]:
    """Rank every knowledge record against ``query`` (BM25, title-weighted)."""
    if kinds is not None and not kinds <= KINDS:
        raise ValueError(f"unknown kinds {sorted(kinds - KINDS)}; valid: {sorted(KINDS)}")
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_LIMIT}")
    expression = match_expression(query, all_terms=all_terms)
    if expression is None:
        return []
    _build_index(conn)
    sql = ("SELECT ref, kind, title, family, status, created_at,"
           " snippet(knowledge_fts, 3, '[', ']', ' … ', 24) AS snippet,"
           " bm25(knowledge_fts, 0, 0, 3.0, 1.0) AS score"
           " FROM temp.knowledge_fts WHERE knowledge_fts MATCH ?")
    params: list[Any] = [expression]
    if kinds:
        sql += f" AND kind IN ({','.join('?' for _ in kinds)})"
        params.extend(sorted(kinds))
    if family is not None:
        sql += " AND family = ?"
        params.append(family)
    if not include_superseded:
        sql += " AND NOT (kind IN ('finding','report','note') AND status = 'superseded')"
    sql += " ORDER BY score LIMIT ?"
    params.append(limit)
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.execute("DROP TABLE IF EXISTS temp.knowledge_fts")
    return [{"ref": r["ref"], "kind": r["kind"], "title": r["title"], "family": r["family"],
             "status": r["status"], "created_at": r["created_at"], "snippet": r["snippet"],
             "score": round(-float(r["score"]), 4), "authority": KIND_AUTHORITY[r["kind"]]}
            for r in rows]


def brief(conn: sqlite3.Connection, *, text: str, family: str | None = None,
          exclude_ref: str | None = None, per_kind: int = 5) -> dict[str, Any]:
    """Prior knowledge for a proposed or claimed hypothesis, grouped for a research prompt.

    The groups answer the questions a researcher asks before spending a cycle. What did we
    conclude (findings)? What already failed (negative results, refuted ideas, failed attempts)?
    What is similar (ideas and strategies)? The output is bounded, labelled and advisory.
    """
    if not 1 <= per_kind <= 20:
        raise ValueError("per_kind must be between 1 and 20")
    hits = [h for h in search(conn, text, limit=MAX_LIMIT) if h["ref"] != exclude_ref]
    groups: dict[str, list[dict[str, Any]]] = {
        "findings": [], "failures": [], "similar_ideas": [], "strategies": [], "sources": []}
    for hit in hits:
        kind = hit["kind"]
        if kind in ("finding", "report", "note"):
            key = "findings"
        elif kind == "negative_result" or (kind == "idea" and hit["status"] == "refuted") or (
                kind == "attempt" and hit["status"] not in ("candidate_preview_pass", "unfinished")
        ) or (kind == "gate" and hit["status"] == "failed"):
            key = "failures"
        elif kind == "idea":
            key = "similar_ideas"
        elif kind in ("strategy", "gate"):
            key = "strategies"
        else:
            key = "sources"
        if len(groups[key]) < per_kind:
            groups[key].append(hit)
    family_findings: list[dict[str, Any]] = []
    if family:
        family_findings = [
            {"ref": f"research_findings:{r['id']}", "kind": r["kind"], "title": r["title"],
             "created_at": r["created_at"], "authority": "advisory"}
            for r in conn.execute(
                "SELECT id, kind, title, created_at FROM research_findings f WHERE family = ?"
                " AND NOT EXISTS (SELECT 1 FROM research_findings s WHERE s.supersedes_id = f.id)"
                " ORDER BY id DESC LIMIT ?", (family, per_kind))]
    return {"schema_version": "knowledge-brief/v1", "authority": "none",
            "query_signature": signature("", text), "family": family,
            "family_findings": family_findings, **groups,
            "note": "Advisory prior knowledge. Cite the refs you build on; explain what differs "
                    "from any similar prior attempt before re-running it."}
