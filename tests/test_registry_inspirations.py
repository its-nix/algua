"""The registry-backed inspirations queue (v55): storage, acceptance, import-vault and export."""
import json
import os

import pytest

from algua.contracts.idea import (
    DataCapability,
    Horizon,
    IdeaStatus,
    Market,
    Obscurity,
    SourceType,
)
from algua.knowledge.frontmatter import parse_doc
from algua.registry.db import connect, migrate
from algua.registry.ideas import IdeaRepository, InspirationLink
from algua.registry.inspirations import (
    InspirationExistsError,
    InspirationRepository,
    accept_staged,
)
from algua.registry.inspirations_transfer import export_notes, import_vault

CATS = {"momentum", "mean_reversion"}
NOTE_ID = "2026-09-08-quiet-turnover-drift"
GOOD = """---
id: 2026-09-08-quiet-turnover-drift
found_at: 2026-09-08
source_url: https://example.com/post?utm_source=x&id=7#frag
venue: blog/example
source_kind: blog
category: momentum
market: us_equities
horizon: weekly
mechanism: crowded names mean-revert when attention fades
obscurity: niche
status: fresh
---
The post claims quietly declining turnover predicts drift.

> "we found the quiet ones drift" (short quote)

Doubtful: sample is 2019-2021 only.
"""


def _note(note_id: str) -> str:
    return GOOD.replace(NOTE_ID, note_id)


def _human(note_id: str) -> str:
    return (GOOD.replace(NOTE_ID, note_id).replace("source_kind: blog", "source_kind: human")
                .replace("venue: blog/example", "venue: inbox")
                .replace("obscurity: niche", "obscurity: human"))


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path / "registry.db")
    migrate(c)
    yield c
    c.close()


@pytest.fixture
def repo(conn):
    return InspirationRepository(conn)


def _insert(repo, text):
    fm, body = parse_doc(text)
    return repo.insert(fm, body)


def _link_idea(conn, inspiration_id: str, title: str = "quiet turnover drift idea") -> int:
    return IdeaRepository(conn).add(
        title=title, hypothesis=f"{title} hypothesis", family=None, tags=[],
        source_type=SourceType.INSPIRATION, source_ref=None, source_date=None, source_note=None,
        required_data=[DataCapability.OHLCV], status=IdeaStatus.OPEN, category="momentum",
        market=Market.US_EQUITIES, horizon=Horizon.DAILY, falsification="refuted if y",
        created_by_run="t",
        inspirations=[InspirationLink(inspiration_id, "blog/example", Obscurity.NICHE)]).id


# --- repository ----------------------------------------------------------------------------------

def test_insert_get_render_roundtrip_and_duplicate_refused(repo):
    _insert(repo, GOOD)
    fm = repo.get(NOTE_ID)
    assert fm["status"] == "fresh" and fm["leaps"] == []
    assert fm["found_at"] == "2026-09-08" and fm["venue"] == "blog/example"
    rendered_fm, body = parse_doc(repo.render(NOTE_ID))
    assert body == parse_doc(GOOD)[1] and rendered_fm["mechanism"] == fm["mechanism"]
    with pytest.raises(InspirationExistsError):
        _insert(repo, GOOD)
    assert repo.get("2026-09-08-missing-note") is None


def test_insert_refuses_a_row_missing_a_column_field(repo):
    fm, body = parse_doc(GOOD)
    del fm["venue"]
    with pytest.raises(ValueError, match="missing: venue"):
        repo.insert(fm, body)


def test_list_human_first_then_newest_with_filters(repo):
    _insert(repo, _note("2026-11-10-a-paper-note"))
    _insert(repo, _human("2026-11-01-inbox-b-idea"))
    _insert(repo, _note("2026-09-07-spent-note"))
    repo.mark_exhausted("2026-09-07-spent-note")
    assert [n["id"] for n in repo.list()] == [
        "2026-11-01-inbox-b-idea", "2026-11-10-a-paper-note", "2026-09-07-spent-note"]
    assert [n["id"] for n in repo.list(source_kind="human")] == ["2026-11-01-inbox-b-idea"]
    assert [n["id"] for n in repo.list(exclude_status="exhausted", limit=1)] == [
        "2026-11-01-inbox-b-idea"]
    assert [n["id"] for n in repo.list(status="exhausted")] == ["2026-09-07-spent-note"]


def test_mark_used_derives_leaps_and_is_idempotent(conn, repo):
    _insert(repo, GOOD)
    idea_id = _link_idea(conn, NOTE_ID)
    with pytest.raises(ValueError, match="not linked"):
        repo.mark_used(NOTE_ID, idea_id=idea_id + 99)
    assert repo.get(NOTE_ID)["status"] == "fresh"
    fm = repo.mark_used(NOTE_ID, idea_id=idea_id)
    assert fm["status"] == "used" and fm["leaps"] == [idea_id]
    assert repo.mark_used(NOTE_ID, idea_id=idea_id) == fm
    exhausted = repo.mark_exhausted(NOTE_ID)
    assert exhausted["status"] == "exhausted" and exhausted["leaps"] == [idea_id]
    # used never moves back from exhausted
    assert repo.mark_used(NOTE_ID, idea_id=idea_id)["status"] == "exhausted"
    with pytest.raises(KeyError):
        repo.mark_exhausted("2026-09-08-missing-note")


# --- accept_staged -------------------------------------------------------------------------------

def test_accept_inserts_valid_rejects_invalid_and_records_seen(tmp_path, repo):
    staged = tmp_path / "staged"
    staged.mkdir()
    (staged / f"{NOTE_ID}.md").write_text(GOOD)
    (staged / "BAD NAME.md").write_text(GOOD)
    (staged / "2026-09-08-too-big.md").write_text(GOOD + "x" * 20000)
    (staged / "2026-09-08-broken-yaml-note.md").write_text("---\nid: [unclosed\n---\nbody\n")
    (staged / "2026-09-08-dangling-note.md").symlink_to(staged / "does-not-exist.md")
    seen = tmp_path / "data" / "inspirations-seen.jsonl"
    out = accept_staged(repo, staged_dir=staged, seen_path=seen, categories=CATS,
                        run_stamp="f1", max_notes=10)
    assert out["accepted"] == [NOTE_ID]
    reasons = {r["file"]: r["reasons"] for r in out["rejected"]}
    assert "bad filename" in reasons["BAD NAME.md"][0]
    assert "too large" in reasons["2026-09-08-too-big.md"][0]
    assert "unparseable frontmatter" in reasons["2026-09-08-broken-yaml-note.md"][0]
    assert reasons["2026-09-08-dangling-note.md"] == ["not a regular file"]
    assert repo.get_with_body(NOTE_ID)[1] == parse_doc(GOOD)[1]
    assert "example.com/post?id=7" in seen.read_text()
    out2 = accept_staged(repo, staged_dir=staged, seen_path=seen, categories=CATS,
                         run_stamp="f2", max_notes=10)
    assert out2["accepted"] == []
    assert any("already seen" in r for rej in out2["rejected"] for r in rej["reasons"])


def test_accept_refuses_an_id_already_in_the_registry_and_caps(tmp_path, repo):
    _insert(repo, GOOD)
    staged = tmp_path / "staged"
    staged.mkdir()
    (staged / f"{NOTE_ID}.md").write_text(GOOD)
    for i in (1, 2):
        (staged / f"2026-09-0{i}-other-note.md").write_text(
            _note(f"2026-09-0{i}-other-note").replace("id=7", f"id={i}0"))
    out = accept_staged(repo, staged_dir=staged, seen_path=tmp_path / "seen.jsonl",
                        categories=CATS, run_stamp="f", max_notes=1)
    reasons = {r["file"]: r["reasons"] for r in out["rejected"]}
    assert reasons[f"{NOTE_ID}.md"] == ["id already exists in the registry"]
    assert out["accepted"] == ["2026-09-01-other-note"]
    assert reasons["2026-09-02-other-note.md"] == ["max_notes reached"]


# --- import-vault --------------------------------------------------------------------------------

def _vault(tmp_path):
    d = tmp_path / "kb" / "inspirations"
    d.mkdir(parents=True)
    (d / "_sources.yaml").write_text("venues: []\n")
    (d / f"{NOTE_ID}.md").write_text(GOOD)
    (d / "2026-09-07-used-note.md").write_text(
        _note("2026-09-07-used-note").replace("status: fresh", "status: used\nleaps:\n- 1\n- 777"))
    (d / "2026-09-06-spent-note.md").write_text(
        _note("2026-09-06-spent-note").replace("status: fresh", "status: exhausted")
        .replace("found_at: 2026-09-08", "found_at: not-a-date"))
    (d / "2026-09-05-broken.md").write_text("---\nid: [unclosed\n---\nbody\n")
    (d / "Not A Note.md").write_text(GOOD)
    return d


def test_import_vault_is_lossless_idempotent_and_never_touches_files(tmp_path, conn, repo):
    d = _vault(tmp_path)
    assert _link_idea(conn, "2026-09-07-used-note") == 1
    os.utime(d / "2026-09-06-spent-note.md", (1_700_000_000, 1_700_000_000))
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in d.iterdir()}

    dry = import_vault(repo, d, dry_run=True)
    assert dry["imported"] == 3 and repo.list() == []

    out = import_vault(repo, d)
    assert {k: out[k] for k in ("scanned", "imported", "already_present", "conflict",
                                "skipped_invalid", "leaps_not_linked")} == {
        "scanned": 5, "imported": 3, "already_present": 0, "conflict": 0,
        "skipped_invalid": 2, "leaps_not_linked": 1}
    assert out["leaps_not_linked_notes"] == [{"id": "2026-09-07-used-note", "idea_ids": [777]}]
    assert {d["file"] for d in out["details"]} == {"2026-09-05-broken.md", "Not A Note.md"}
    statuses = {n["id"]: (n["status"], n["leaps"]) for n in repo.list()}
    assert statuses == {NOTE_ID: ("fresh", []), "2026-09-07-used-note": ("used", [1]),
                        "2026-09-06-spent-note": ("exhausted", [])}
    stored = json.loads(conn.execute(
        "SELECT frontmatter_json FROM inspirations WHERE id=?", (NOTE_ID,)).fetchone()[0])
    assert "status" not in stored and "leaps" not in stored
    assert stored == {k: str(v) for k, v in parse_doc(GOOD)[0].items() if k != "status"}
    assert repo.get_with_body(NOTE_ID)[1] == parse_doc(GOOD)[1]
    accepted = dict(conn.execute("SELECT id, accepted_at FROM inspirations").fetchall())
    assert accepted[NOTE_ID] == "2026-09-08T00:00:00+00:00"
    assert accepted["2026-09-06-spent-note"].startswith("2023-11-14T22:13:20")

    again = import_vault(repo, d)
    assert (again["imported"], again["already_present"], again["conflict"]) == (0, 3, 0)
    assert {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in d.iterdir()} == before


def test_import_vault_reports_conflict_and_never_overwrites(tmp_path, repo):
    d = _vault(tmp_path)
    import_vault(repo, d)
    repo.mark_exhausted(NOTE_ID)  # a status that advanced in the registry is not a conflict
    (d / "2026-09-07-used-note.md").write_text(
        (d / "2026-09-07-used-note.md").read_text().replace("predicts drift", "edited body"))
    out = import_vault(repo, d)
    assert (out["imported"], out["already_present"], out["conflict"]) == (0, 2, 1)
    rows = {r["id"]: r for r in out["details"] if "id" in r}
    assert rows["2026-09-07-used-note"]["outcome"] == "conflict"
    assert rows[NOTE_ID]["status"] == {"vault": "fresh", "registry": "exhausted"}
    assert "edited body" not in repo.get_with_body("2026-09-07-used-note")[1]


def test_import_vault_missing_directory_is_empty(tmp_path, repo):
    assert import_vault(repo, tmp_path / "nope")["scanned"] == 0


# --- export --------------------------------------------------------------------------------------

def test_export_renders_notes_and_honours_exclude_status(tmp_path, conn, repo):
    _insert(repo, GOOD)
    _insert(repo, _note("2026-09-07-spent-note"))
    repo.mark_exhausted("2026-09-07-spent-note")
    out = tmp_path / "scratch" / "kb" / "inspirations"
    assert export_notes(repo, out, exclude_status="exhausted") == [NOTE_ID]
    assert [p.name for p in out.iterdir()] == [f"{NOTE_ID}.md"]
    fm, body = parse_doc((out / f"{NOTE_ID}.md").read_text())
    assert fm["id"] == NOTE_ID and fm["status"] == "fresh" and body == parse_doc(GOOD)[1]
    assert sorted(export_notes(repo, out)) == ["2026-09-07-spent-note", NOTE_ID]
