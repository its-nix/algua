"""Unified research knowledge: findings (v55), FTS5 retrieval, briefs, dedup and vault import."""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner

from algua.cli.main import app
from algua.knowledge.vault_import import git_blob_id, scan_vault
from algua.registry import knowledge_search
from algua.registry.db import connect, migrate
from algua.registry.findings import FindingError, FindingRepository
from algua.registry.worker_findings import record_worker_findings

runner = CliRunner()


def cli(*args: str) -> dict:
    result = runner.invoke(app, list(args))
    return json.loads(result.output)


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    c = connect(tmp_path / "registry.db")
    migrate(c)
    return c


def _seed(conn: sqlite3.Connection) -> None:
    now = datetime.now(UTC).isoformat()
    conn.execute(
        "INSERT INTO ideas (id, title, hypothesis, family, tags, source_type, required_data,"
        " status, signature, created_at, updated_at, falsification) VALUES"
        " (1, 'Short-term reversal in illiquid midcaps', 'Weekly losers among illiquid midcaps"
        " rebound as liquidity providers are compensated', 'reversal', '[]', 'manual', '[]',"
        " 'refuted', 'sig1', ?, ?, 'Holdout Sharpe <= 0 refutes'),"
        " (2, 'Earnings drift after guidance raises', 'Post-announcement drift persists for"
        " guidance raisers', 'events', '[]', 'manual', '[]', 'open', 'sig2', ?, ?, NULL)",
        (now, now, now, now))
    conn.execute(
        "INSERT INTO negative_results (created_at, strategy_name, kind, verdict, actor, reason,"
        " hypothesis, source) VALUES (?, 'midcap_reversal_v1', 'gate_fail', 'FAIL', 'agent',"
        " 'holdout sharpe negative; reversal premium vanished after costs',"
        " 'weekly reversal illiquid midcaps', 'auto:research_promote')", (now,))
    conn.commit()


def test_findings_require_evidence_and_limitations(conn):
    _seed(conn)
    repo = FindingRepository(conn)
    base = dict(kind="finding", title="Reversal dies after costs", evidence_mode="AGENT_SYNTHESIS",
                actor="agent", source="test", statement="Weekly midcap reversal is cost-bound.")
    with pytest.raises(FindingError, match="evidence"):
        repo.record(**base, evidence_refs=[], limitations="Single snapshot.")
    with pytest.raises(FindingError, match="limitations"):
        repo.record(**base, evidence_refs=["negative_results:1"], limitations="  ")
    with pytest.raises(FindingError, match="no existing record"):
        repo.record(**base, evidence_refs=["negative_results:99"], limitations="x")
    with pytest.raises(FindingError, match="unknown evidence reference"):
        repo.record(**base, evidence_refs=["mlruns:abc"], limitations="x")
    finding, created = repo.record(**base, evidence_refs=["negative_results:1", "ideas:1"],
                                   limitations="One proxy snapshot; costs at 10 bp.")
    assert created and finding.to_dict()["authority"] == "none"
    again, created_again = repo.record(**base, evidence_refs=["ideas:1", "negative_results:1"],
                                       limitations="One proxy snapshot; costs at 10 bp.")
    assert again.id == finding.id and not created_again  # idempotent on content


def test_findings_are_append_only_and_superseded_not_edited(conn):
    _seed(conn)
    repo = FindingRepository(conn)
    first, _ = repo.record(kind="finding", title="v1", statement="claim", family="reversal",
                           evidence_refs=["ideas:1"], limitations="thin", actor="agent",
                           evidence_mode="AGENT_SYNTHESIS", source="test")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("UPDATE research_findings SET title = 'edited' WHERE id = ?", (first.id,))
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("DELETE FROM research_findings WHERE id = ?", (first.id,))
    second, _ = repo.record(kind="finding", title="v2", statement="corrected claim",
                            family="reversal", evidence_refs=["ideas:1"], limitations="thin",
                            actor="agent", evidence_mode="AGENT_SYNTHESIS", source="test",
                            supersedes_id=first.id)
    assert repo.get(first.id).superseded_by == second.id
    assert [f.id for f in repo.list(family="reversal")] == [second.id]
    assert {f.id for f in repo.list(family="reversal", include_superseded=True)} == {
        first.id, second.id}
    with pytest.raises(FindingError, match="already superseded"):
        repo.record(kind="finding", title="v2b", statement="fork", evidence_refs=["ideas:1"],
                    limitations="thin", actor="agent", evidence_mode="AGENT_SYNTHESIS",
                    source="test", supersedes_id=first.id)


def test_search_spans_kinds_ranks_and_is_injection_safe(conn):
    _seed(conn)
    FindingRepository(conn).record(
        kind="finding", title="Illiquid reversal premium is consumed by costs",
        statement="Across cycles the midcap reversal edge disappears at 10 bp.",
        evidence_refs=["negative_results:1"], limitations="Proxy universe.",
        family="reversal", actor="agent", evidence_mode="AGENT_SYNTHESIS", source="test")
    hits = knowledge_search.search(conn, "illiquid reversal")
    kinds = {h["kind"] for h in hits}
    assert {"idea", "negative_result", "finding"} <= kinds
    assert hits[0]["kind"] in {"finding", "idea"}  # title matches rank first
    assert all(h["ref"].split(":")[0] in {"ideas", "negative_results", "research_findings"}
               for h in hits)
    # FTS operators and quotes in user text are treated as words, never as syntax.
    assert knowledge_search.search(conn, 'reversal" OR NEAR(*) -- ') != []
    assert knowledge_search.search(conn, "!!!") == []
    assert knowledge_search.search(conn, "reversal", kinds={"negative_result"})[0]["kind"] == (
        "negative_result")
    # The per-query index lives in TEMP only: nothing is persisted in the registry.
    assert conn.execute("SELECT count(*) FROM sqlite_master WHERE name LIKE '%fts%'"
                        ).fetchone()[0] == 0


def test_brief_groups_prior_failures_and_findings(conn):
    _seed(conn)
    FindingRepository(conn).record(
        kind="finding", title="Reversal edge is cost-bound", statement="Midcap reversal fails.",
        evidence_refs=["negative_results:1"], limitations="Proxy data.", family="reversal",
        actor="agent", evidence_mode="AGENT_SYNTHESIS", source="test")
    out = knowledge_search.brief(conn, text="weekly reversal of illiquid midcap losers",
                                 family="reversal", exclude_ref="ideas:2")
    assert out["authority"] == "none"
    assert [h["ref"] for h in out["findings"]] == ["research_findings:1"]
    failure_refs = {h["ref"] for h in out["failures"]}
    assert {"negative_results:1", "ideas:1"} <= failure_refs  # refuted idea counts as a failure
    assert out["family_findings"][0]["ref"] == "research_findings:1"


def test_worker_findings_only_cite_inherited_or_own_evidence(conn):
    _seed(conn)
    claimed = datetime.now(UTC)
    conn.execute("INSERT INTO idea_attempts (idea_id, run_stamp, claim_token, claimed_at)"
                 " VALUES (2, 'cyc-1', 't', ?)", (claimed.isoformat(),))
    later = (claimed + timedelta(minutes=5)).isoformat()
    conn.execute("INSERT INTO negative_results (created_at, kind, verdict, actor, reason, source)"
                 " VALUES (?, 'dead_end', 'x', 'agent', 'after claim', 'manual')", (later,))
    conn.execute("UPDATE negative_results SET created_at = ? WHERE id = 1",
                 ((claimed - timedelta(days=1)).isoformat(),))
    conn.commit()
    archive = "archive:cyc-1/public-evidence.json#sha256=" + "a" * 64
    report = record_worker_findings(conn, cycle_id="cyc-1", archive_ref=archive, findings=[
        {"title": "Drift needs guidance data", "statement": "No guidance feed; untestable.",
         "evidence_refs": ["idea_attempts:1", "scratch:cyc-1:runs:4", "negative_results:1"],
         "limitations": "No data.", "family": "events"},
        {"title": "bad scratch", "statement": "s", "limitations": "l",
         "evidence_refs": ["scratch:other:runs:1"]},
        {"title": "post-claim id", "statement": "s", "limitations": "l",
         "evidence_refs": ["negative_results:2"]},
        {"title": "no limitations", "statement": "s", "evidence_refs": ["ideas:2"]},
    ])
    assert len(report["recorded"]) == 1 and len(report["refused"]) == 3
    finding = FindingRepository(conn).get(report["recorded"][0])
    assert finding.evidence_mode == "UNVERIFIED_WORKER" and archive in finding.evidence_refs
    again = record_worker_findings(conn, cycle_id="cyc-1", archive_ref=archive, findings=[
        {"title": "Drift needs guidance data", "statement": "No guidance feed; untestable.",
         "evidence_refs": ["idea_attempts:1", "scratch:cyc-1:runs:4", "negative_results:1"],
         "limitations": "No data.", "family": "events"}])
    assert again["duplicate"] == report["recorded"]
    with pytest.raises(FindingError, match="no claimed attempts"):
        record_worker_findings(conn, cycle_id="unknown", archive_ref=None, findings=[])


def _vault(root: Path) -> Path:
    vault = root / "algua-kb"
    (vault / "research-runs").mkdir(parents=True)
    (vault / "operations").mkdir()
    (vault / "principles").mkdir()
    (vault / "experience").mkdir()
    (vault / "strategies" / "families").mkdir(parents=True)
    (vault / "research-runs" / "20260814-150000.md").write_text(
        "# Research Run 20260814-150000\n\nLow-volatility consensus survived walk-forward.\n")
    (vault / "operations" / "smoke.md").write_text("# Paper smoke\n\nRound trip filled.\n")
    (vault / "principles" / "research-methodology.md").write_text("# Method\n")
    (vault / "strategies" / "low_vol.md").write_text(
        "---\nname: low_vol\nfamily: '[[low_volatility]]'\ncreated: '2026-08-14'\n---\n"
        "## Hypothesis\n\nCalm names earn more per unit risk.\n\n## Derivation\n\n"
        "_Forked from what; what changed._\n\n## Results\n\n<!-- ALGUA:RESULTS -->\n"
        "generated\n<!-- /ALGUA:RESULTS -->\n\n## Verdict & next\n\n"
        "_What was learned; the next idea as a [[link]]._\n")
    (vault / "strategies" / "untouched.md").write_text(
        "---\nname: untouched\n---\n## Hypothesis\n\n_What edge is claimed, and why._\n")
    return vault


def test_scan_vault_keeps_unique_prose_and_skips_projections(tmp_path):
    vault = _vault(tmp_path)
    scan = scan_vault(vault)
    by_path = {r.source_path: r for r in scan.records}
    assert set(by_path) == {"research-runs/20260814-150000.md", "operations/smoke.md",
                            "strategies/low_vol.md"}
    report = by_path["research-runs/20260814-150000.md"]
    assert report.kind == "report" and report.evidence_mode == "UNVERIFIED_WORKER"
    assert report.created_at == "2026-08-14T15:00:00+00:00"
    raw = (vault / "research-runs" / "20260814-150000.md").read_bytes()
    assert report.evidence_refs == [
        f"git:algua-kb/research-runs/20260814-150000.md@{git_blob_id(raw)}"]
    assert report.statement == raw.decode()  # verbatim, lossless
    prose = by_path["strategies/low_vol.md"]
    assert "Calm names" in prose.statement and "generated" not in prose.statement
    assert "Forked from what" not in prose.statement and prose.family == "low_volatility"
    skipped = {s["path"]: s["reason"] for s in scan.skipped}
    assert "strategies/untouched.md" in skipped and "principles/" in skipped
    assert "experience/" in skipped


def test_import_vault_cli_is_idempotent_and_never_writes_the_vault(tmp_path, monkeypatch):
    vault = _vault(tmp_path)
    before = {p: p.read_bytes() for p in vault.rglob("*") if p.is_file()}
    dry = cli("research", "knowledge", "import-vault", "--dir", str(vault), "--dry-run")
    assert dry["ok"] and dry["imported"] == 3
    assert cli("research", "knowledge", "finding", "list")["count"] == 0
    first = cli("research", "knowledge", "import-vault", "--dir", str(vault))
    assert first["ok"] and first["imported"] == 3 and first["already_present"] == 0
    second = cli("research", "knowledge", "import-vault", "--dir", str(vault))
    assert second["imported"] == 0 and second["already_present"] == 3
    assert {p: p.read_bytes() for p in vault.rglob("*") if p.is_file()} == before
    hits = cli("research", "knowledge", "search", "low volatility consensus")["hits"]
    assert hits and hits[0]["kind"] == "report"


def test_cli_finding_round_trip_and_dedup_related_knowledge(tmp_path):
    conn = connect(tmp_path / "_default_isolated_registry.db")  # conftest's isolated registry
    migrate(conn)
    _seed(conn)
    conn.close()
    refused = runner.invoke(app, ["research", "knowledge", "finding", "add", "--title", "t",
                                  "--statement", "s", "--evidence", "ideas:99",
                                  "--limitations", "l"])
    assert refused.exit_code != 0 and "no existing record" in refused.output
    out = cli("research", "knowledge", "finding", "add", "--title", "Reversal is cost-bound",
              "--statement", "Edge vanishes after 10 bp.", "--evidence", "negative_results:1",
              "--evidence", "ideas:1", "--limitations", "Proxy data only.",
              "--family", "reversal")
    assert out["ok"] and out["created"] and out["finding"]["evidence_mode"] == "AGENT_SYNTHESIS"
    shown = cli("research", "knowledge", "finding", "show", str(out["finding"]["id"]))
    assert shown["finding"]["evidence_refs"] == ["negative_results:1", "ideas:1"]
    brief = cli("research", "knowledge", "brief", "--idea", "2")
    assert brief["ok"], brief
    assert brief["authority"] == "none"
    dedup = cli("research", "idea", "dedup-check", "--title", "Weekly reversal of midcap losers",
                "--hypothesis", "illiquid losers rebound", "--family", "reversal")
    refs = {h["ref"] for h in dedup["related_knowledge"]}
    assert "negative_results:1" in refs and "research_findings:1" in refs


def test_agent_drivers_retrieve_prior_knowledge_before_research():
    """Prior findings must reach the next run: the research prompt runs the brief and records
    trailer findings authority-side; leap injects current findings as untrusted data."""
    root = Path(__file__).resolve().parents[1] / ".opencode" / "scripts"
    research = (root / "run-research-loop.sh").read_text()
    assert "research knowledge brief --idea" in research
    assert "research knowledge record-cycle" in research
    assert "algua-kb/strategies/_index.md" not in research
    leap = (root / "leap.sh").read_text()
    assert "research knowledge finding list --summary" in leap
