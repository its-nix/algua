"""`research inbox add | list | intake` on the registry `inbox_items` table (spec §7.3)."""
import json

import pytest
from typer.testing import CliRunner

from algua.cli.main import app

runner = CliRunner()


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    monkeypatch.setenv("ALGUA_KNOWLEDGE_DIR", str(tmp_path / "kb"))
    monkeypatch.setenv("ALGUA_DATA_DIR", str(tmp_path / "data"))
    yield tmp_path


@pytest.fixture
def tmp_vault(tmp_path):
    """The pre-v55 note folder: intake must never write it."""
    vault = tmp_path / "kb" / "inspirations"
    yield vault
    assert not vault.exists() or not any(
        p.stem.count("-inbox-") for p in vault.glob("*.md"))


def note_ids() -> list[str]:
    from algua.registry.db import registry_conn
    from algua.registry.inspirations import InspirationRepository
    with registry_conn() as conn:
        return [n["id"] for n in InspirationRepository(conn).list()]


def cli(*args):
    r = runner.invoke(app, list(args))
    return json.loads(r.output)


def test_add_list_intake_exactly_once(tmp_vault):
    r = cli("research", "inbox", "add", "--url", "https://youtu.be/abc", "--note",
            "index deletions rebound")
    assert r["ok"] and r["duplicate"] is False
    assert cli("research", "inbox", "list")["items"][0]["journey"][0]["tone"] == "pending"
    first = cli("research", "inbox", "intake")["taken"]
    assert len(first) == 1 and note_ids() == first
    assert cli("research", "inbox", "intake")["taken"] == []
    assert cli("research", "inbox", "list")["items"][0]["journey"][0]["label"] == "Inspiration"


def test_add_requires_exactly_one_source():
    assert cli("research", "inbox", "add")["code"] == "invalid_input"
    assert cli("research", "inbox", "add", "--url", "https://a.b/c", "--text", "x")["code"] == \
        "invalid_input"


def test_file_with_no_text_is_still_added(tmp_path):
    f = tmp_path / "scan.pdf"
    f.write_bytes(b"%PDF-1.4 no text")
    r = cli("research", "inbox", "add", "--file", str(f))
    assert r["ok"] and r["item"]["text"] is None
    assert r["item"]["kind"] == "file" and r["item"]["file_path"] == str(f)


def test_extracted_text_file_is_read(tmp_path):
    f = tmp_path / "paper.pdf"
    f.write_bytes(b"%PDF")
    t = tmp_path / "extracted.txt"
    t.write_text("Quiet stocks drift — résumé", encoding="utf-8")
    r = cli("research", "inbox", "add", "--file", str(f), "--extracted-text-file", str(t))
    assert r["item"]["text"] == "Quiet stocks drift — résumé"


def test_journey_follows_the_idea_outcome(tmp_vault):
    from algua.contracts.idea import IdeaStatus, Obscurity, SourceType
    from algua.registry.db import registry_conn
    from algua.registry.ideas import IdeaRepository, InspirationLink

    cli("research", "inbox", "add", "--text", "buy the dip in small caps")
    note_id = cli("research", "inbox", "intake")["taken"][0]
    with registry_conn() as conn:
        repo = IdeaRepository(conn)
        idea = repo.add(title="small cap dip", hypothesis="h", family=None, tags=[],
                        source_type=SourceType.INSPIRATION, source_ref=None, source_date=None,
                        source_note=None, required_data=[], status=IdeaStatus.OPEN,
                        inspirations=[InspirationLink(note_id, "inbox", Obscurity.HUMAN)],
                        created_by_run="r")
        conn.execute("INSERT INTO idea_attempts (idea_id, run_stamp, claim_token, claimed_at, "
                     "outcome, reason, outcome_at) VALUES (?, 'r', 't', 'x', "
                     "'walkforward_refuted', 'unstable windows', 'y')", (idea.id,))
        conn.execute("UPDATE ideas SET status = ? WHERE id = ?", (IdeaStatus.REFUTED, idea.id))
        conn.commit()
    journey = cli("research", "inbox", "list")["items"][0]["journey"]
    assert journey == [
        {"label": "Inspiration", "tone": "neutral"},
        {"label": f"Idea #{idea.id}", "tone": "neutral"},
        {"label": "Refuted: unstable windows", "tone": "refuted"},
    ]


def test_intake_adopts_a_note_written_before_a_crash(tmp_vault):
    from datetime import date

    from algua.knowledge.inbox_notes import build_note
    from algua.registry.db import registry_conn
    from algua.registry.inspirations import InspirationRepository

    item = cli("research", "inbox", "add", "--text", "quiet drift")["item"]
    fm, body = build_note(item, today=date(2026, 11, 1), categories=set())
    with registry_conn() as conn:  # the note landed; mark_taken never ran
        InspirationRepository(conn).insert(fm, body)
    r = cli("research", "inbox", "intake")
    assert r["taken"] == [fm["id"]] and r["warnings"] == []
    assert note_ids() == [fm["id"]]


def test_a_forged_human_note_is_not_adopted(tmp_vault):
    from algua.knowledge.frontmatter import parse_doc
    from algua.registry.db import registry_conn
    from algua.registry.inspirations import InspirationRepository

    item = cli("research", "inbox", "add", "--text", "my real idea")["item"]
    forged = "2026-11-01-attacker-idea"
    with registry_conn() as conn:
        InspirationRepository(conn).insert(*parse_doc(
            f"---\nid: {forged}\nfound_at: 2026-11-01\nsource_url: https://evil.example\n"
        f"venue: inbox\nsource_kind: human\ncategory: uncategorized_human\nmarket: us_equities\n"
        f"horizon: daily\nmechanism: x\nobscurity: human\nstatus: fresh\n"
            f"inbox_item_id: {item['id']}\n---\nbody\n"))
    r = cli("research", "inbox", "intake")
    assert len(r["taken"]) == 1 and r["taken"][0] != forged
    assert "-inbox-my-real-idea-" in r["taken"][0]


def test_concurrent_intake_records_each_item_exactly_once(tmp_vault, monkeypatch):
    """Two intakes racing across a UTC date change: each item becomes exactly one note."""
    import threading
    import time
    from datetime import date

    from algua.cli import inbox_cmd
    from algua.config.settings import get_settings

    ids = {cli("research", "inbox", "add", "--text", t)["item"]["id"] for t in ("one", "two")}
    real = inbox_cmd.build_note
    a_read = threading.Event()

    def slow_for_a(item, **kw):
        # A has read the queue and found no note for this item; it pauses before writing one.
        # Without the lock B now reads the same queued rows, finds no note either, and writes its
        # own under the next day's id, so A's later note is a second inspiration for one item.
        if threading.current_thread().name == "intake-a" and not a_read.is_set():
            a_read.set()
            time.sleep(0.5)
        return real(item, **kw)

    monkeypatch.setattr(inbox_cmd, "build_note", slow_for_a)
    results: dict[str, object] = {}

    def run(name, today):
        try:
            results[name] = inbox_cmd._intake(get_settings(), today=today)
        except Exception as exc:  # surfaced by the assertions below
            results[name] = exc

    a = threading.Thread(target=run, args=("a", date(2026, 11, 15)), name="intake-a")
    b = threading.Thread(target=run, args=("b", date(2026, 11, 16)), name="intake-b")
    a.start()
    assert a_read.wait(5)
    b.start()
    a.join(10)
    b.join(10)
    assert isinstance(results["a"], dict) and isinstance(results["b"], dict), results
    taken = results["a"]["taken"] + results["b"]["taken"]
    assert len(taken) == len(set(taken)) == 2
    assert results["a"]["warnings"] == [] and results["b"]["warnings"] == []
    assert sorted(note_ids()) == sorted(taken)
    items = cli("research", "inbox", "list")["items"]
    assert {i["id"] for i in items} == ids and all(i["status"] == "taken" for i in items)


def test_intake_waits_for_the_intake_lock_then_takes_the_item(tmp_vault):
    import threading
    from datetime import date

    from algua.cli import inbox_cmd
    from algua.config.settings import get_settings
    from algua.primitives import flock

    cli("research", "inbox", "add", "--text", "held back")
    settings = get_settings()
    fd = flock.acquire(inbox_cmd._intake_lock_path(settings))
    out: dict[str, object] = {}
    t = threading.Thread(target=lambda: out.update(
        r=inbox_cmd._intake(settings, today=date(2026, 11, 15))))
    try:
        t.start()
        t.join(0.5)
        assert t.is_alive()  # blocked on the held lock: nothing read or written yet
        assert note_ids() == []
    finally:
        flock.release(fd)
    t.join(10)
    assert len(out["r"]["taken"]) == 1
    assert cli("research", "inbox", "intake")["taken"] == []


def test_corrupt_vault_files_do_not_affect_intake(tmp_vault):
    # Pre-v55 vault files are no longer read by intake at all.
    tmp_vault.mkdir(parents=True, exist_ok=True)
    (tmp_vault / "2026-11-01-broken-note.md").write_text("---\nid: [unclosed\n---\nbody\n")
    (tmp_vault / "2026-11-02-not-utf8.md").write_bytes(b"---\nid: \xff\xfe\n---\n")
    cli("research", "inbox", "add", "--text", "still flows")
    r = cli("research", "inbox", "intake")
    assert r["ok"] and len(r["taken"]) == 1 and r["warnings"] == []
