"""``algua research knowledge``: one retrieval interface over all research memory, plus findings.

Retrieval reads the registry: hypotheses, attempts, negative results, strategies, gate verdicts,
findings and inspirations. Findings are the synthesized layer. Each one cites typed evidence and
states its limitations, and corrections supersede rather than edit. Everything here is advisory
and grants no gate, qualification or trading authority.
"""
from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path

import typer

from algua.cli._common import ok
from algua.cli.app import emit
from algua.cli.errors import json_errors
from algua.config.settings import get_settings
from algua.knowledge.vault_import import scan_vault
from algua.registry import knowledge_search
from algua.registry.db import registry_conn
from algua.registry.findings import FindingError, FindingRepository
from algua.registry.ideas import IdeaRepository
from algua.registry.worker_findings import record_worker_findings

_KIND_HELP = f"Repeatable: {', '.join(sorted(knowledge_search.KINDS))}."
knowledge_app = typer.Typer(
    no_args_is_help=True,
    help="Search prior research knowledge and record evidence-backed findings (advisory only).")
finding_app = typer.Typer(no_args_is_help=True,
                          help="Synthesized findings: every one cites evidence and limitations.")
knowledge_app.add_typer(finding_app, name="finding")


@knowledge_app.command("search")
@json_errors
def search(
    query: str = typer.Argument(..., help="Free text; FTS syntax is not interpreted."),
    kind: list[str] = typer.Option(None, "--kind", help=_KIND_HELP),
    family: str = typer.Option(None, "--family"),
    limit: int = typer.Option(20, "--limit", min=1, max=knowledge_search.MAX_LIMIT),
    all_terms: bool = typer.Option(False, "--all-terms", help="Require every word (AND)."),
    include_superseded: bool = typer.Option(False, "--include-superseded"),
) -> None:
    """Full-text search (SQLite FTS5, BM25) across every research-knowledge record."""
    with registry_conn() as conn:
        hits = knowledge_search.search(
            conn, query, kinds=set(kind) if kind else None, family=family, limit=limit,
            all_terms=all_terms, include_superseded=include_superseded)
    emit(ok({"query": query, "count": len(hits), "authority": "none", "hits": hits}))


@knowledge_app.command("brief")
@json_errors
def brief(
    idea: int = typer.Option(None, "--idea", help="Brief an existing idea by id."),
    text: str = typer.Option(None, "--text", help="Brief a proposed hypothesis."),
    family: str | None = typer.Option(None, "--family"),
    per_kind: int = typer.Option(5, "--per-kind", min=1, max=20),
) -> None:
    """Prior findings, failures and similar work for a hypothesis, before research starts."""
    if (idea is None) == (text is None):
        raise ValueError("pass exactly one of --idea or --text")
    with registry_conn() as conn:
        exclude = None
        if idea is not None:
            record = IdeaRepository(conn).get(idea)
            text = f"{record.title} {record.hypothesis} {record.falsification or ''}"
            family = family or record.family
            exclude = f"ideas:{idea}"
        assert text is not None
        payload = knowledge_search.brief(conn, text=text, family=family, exclude_ref=exclude,
                                         per_kind=per_kind)
    emit(ok({"idea_id": idea, **payload}))


@finding_app.command("add")
@json_errors
def finding_add(
    title: str = typer.Option(..., "--title"),
    statement: str = typer.Option(..., "--statement"),
    evidence: list[str] = typer.Option(..., "--evidence", help="Repeatable typed reference, "
                                       "e.g. negative_results:12, runs:40, ideas:7."),
    limitations: str = typer.Option(..., "--limitations"),
    family: str = typer.Option(None, "--family"),
    tag: list[str] = typer.Option(None, "--tag"),
    kind: str = typer.Option("finding", "--kind", help="finding | note"),
    supersedes: int = typer.Option(None, "--supersedes", help="Finding id this corrects."),
    actor: str = typer.Option("agent", "--actor", help="agent | human (an audit label)."),
) -> None:
    """Record a synthesized finding. Refused without evidence references or limitations."""
    if kind not in ("finding", "note"):
        raise ValueError("--kind must be finding or note (reports come from import-vault)")
    if actor not in ("agent", "human"):
        raise ValueError("--actor must be agent or human")
    with registry_conn() as conn:
        finding, created = FindingRepository(conn).record(
            kind=kind, title=title, statement=statement, evidence_refs=list(evidence),
            limitations=limitations, family=family, tags=list(tag or []),
            supersedes_id=supersedes, actor=actor, source="cli",
            evidence_mode="HUMAN" if actor == "human" else "AGENT_SYNTHESIS")
    emit(ok({"created": created, "finding": finding.to_dict()}))


@finding_app.command("list")
@json_errors
def finding_list(
    family: str = typer.Option(None, "--family"),
    kind: str = typer.Option(None, "--kind"),
    include_superseded: bool = typer.Option(False, "--include-superseded"),
    limit: int = typer.Option(50, "--limit", min=1, max=500),
    summary: bool = typer.Option(False, "--summary", help="Omit statement bodies."),
) -> None:
    """Current findings (newest first); superseded ones only with --include-superseded."""
    with registry_conn() as conn:
        rows = FindingRepository(conn).list(family=family, kind=kind, limit=limit,
                                            include_superseded=include_superseded)
    findings = [f.to_dict() for f in rows]
    if summary:
        findings = [{k: v for k, v in f.items() if k != "statement"} for f in findings]
    emit(ok({"count": len(findings), "authority": "none", "findings": findings}))


@finding_app.command("show")
@json_errors
def finding_show(finding_id: int = typer.Argument(..., metavar="ID")) -> None:
    """One finding, with its supersession chain position."""
    with registry_conn() as conn:
        finding = FindingRepository(conn).get(finding_id)
    emit(ok({"finding": finding.to_dict()}))


@knowledge_app.command("record-cycle")
@json_errors
def record_cycle(
    run: str = typer.Option(..., "--run", help="Research cycle id (the run stamp)."),
    report: Path = typer.Option(..., "--report", exists=True, dir_okay=False),
    archive_ref: str = typer.Option(None, "--archive-ref",
                                    help="The cycle's retained archive reference."),
) -> None:
    """DRIVER-FACING: record a run report trailer's `findings` as UNVERIFIED_WORKER knowledge.

    Each finding is validated on its own. A refused finding is reported and the others are kept.
    Re-running the command is idempotent.
    """
    findings = _trailer_findings(report)
    with registry_conn() as conn:
        result = record_worker_findings(conn, cycle_id=run, findings=findings,
                                        archive_ref=archive_ref)
    emit(ok(result))


def _trailer_findings(report: Path) -> object:
    """The run report's EOF-anchored JSON trailer ``findings`` (same bounds as read_report).

    The report is worker-written, so it is untrusted. Symlinks are refused, only the last 64 KiB
    is read, and the trailer must be the file's final fenced JSON block.
    """
    if report.is_symlink() or not report.is_file():
        raise FindingError("run report must be a regular file")
    with report.open("rb") as stream:
        stream.seek(0, 2)
        stream.seek(max(0, stream.tell() - 65536))
        text = stream.read().decode("utf-8", errors="replace")
    start = text.rfind("```json")
    match = re.fullmatch(r"\s*(.*?)\s*```\s*", text[start + 7:], re.S) if start >= 0 else None
    if match is None:
        return []
    try:
        trailer = json.loads(match[1])
    except ValueError as exc:
        raise FindingError("run report trailer is not valid JSON") from exc
    return trailer.get("findings", []) if isinstance(trailer, dict) else []


@knowledge_app.command("import-vault")
@json_errors
def import_vault(
    vault: Path = typer.Option(None, "--dir", help="Vault root (default: ALGUA_KNOWLEDGE_DIR)."),
    dry_run: bool = typer.Option(False, "--dry-run"),
) -> None:
    """One-shot, idempotent migration of the vault's unique notes into research_findings.

    Imports run reports, operations notes and authored strategy/family prose. Each record
    cites the git object id of its source file. Never modifies the vault.
    """
    root = vault or get_settings().knowledge_dir
    scan = scan_vault(root)
    imported: list[dict[str, object]] = []
    present: list[dict[str, object]] = []
    failed: list[dict[str, str]] = []
    with registry_conn() as conn:
        repo = FindingRepository(conn)
        known = {r[0] for r in conn.execute("SELECT name FROM strategies")}
        for record in scan.records:
            refs = list(record.evidence_refs)
            if record.strategy and record.strategy in known:
                refs.append(f"strategies:{record.strategy}")
            if dry_run:
                imported.append({"source_path": record.source_path, "kind": record.kind})
                continue
            try:
                finding, created = repo.record(
                    kind=record.kind, title=record.title, statement=record.statement,
                    evidence_refs=refs, limitations=record.limitations,
                    evidence_mode=record.evidence_mode, actor="migration",
                    source=f"vault-import:{record.source_path}", family=record.family,
                    tags=record.tags, created_at=record.created_at
                    or datetime.now(UTC).isoformat(timespec="seconds"))
            except FindingError as exc:
                failed.append({"source_path": record.source_path, "reason": str(exc)})
                continue
            (imported if created else present).append(
                {"source_path": record.source_path, "finding_id": finding.id})
    payload = {"vault": str(root), "dry_run": dry_run, "scanned": len(scan.records),
               "imported": len(imported), "already_present": len(present),
               "failed": len(failed), "records": imported + present, "failures": failed,
               "skipped": scan.skipped}
    emit(ok(payload) if not failed else {"ok": False, **payload})
    if failed:
        raise typer.Exit(1)
