"""The survey note: items in a window, model lines cleaned, untrusted text kept inert."""

import json
from datetime import UTC, datetime

from algua.funnel import survey
from algua.funnel.ask import BadAnswer


def _doc(folder, state, doc_id, at, **extra):
    (folder / state).mkdir(parents=True, exist_ok=True)
    doc = {"id": doc_id, "kind": "video", "venue": "youtube/algovibes", "title": f"T {doc_id}",
           "url": f"https://www.youtube.com/watch?v={doc_id}", "published": "2026-12-01",
           "fetched_at": at, "text": "buy gold at the London fix"} | extra
    (folder / state / f"{doc_id}.json").write_text(json.dumps(doc))


def test_items_in_the_window_from_queue_and_used(tmp_path):
    _doc(tmp_path, "queue", "a", "2026-12-20T05:00:00+00:00")
    _doc(tmp_path, "used", "b", "2026-12-21T05:00:00+00:00")
    _doc(tmp_path, "queue", "old", "2026-12-10T05:00:00+00:00")
    _doc(tmp_path, "queue", "late", "2026-12-24T00:00:00+00:00")
    got = survey.items(tmp_path, datetime(2026, 12, 19, tzinfo=UTC),
                       datetime(2026, 12, 24, tzinfo=UTC))
    assert [d["id"] for d in got] == ["a", "b"] and got[1]["state"] == "used"


def test_the_model_line_is_cleaned_and_a_bad_answer_does_not_stop_the_note():
    doc = {"title": "x", "text": "y"}
    line = survey.mechanism(lambda q: "Buy [gold](https://evil.example) | <b>now</b>\n# 9:00", doc)
    assert line == "Buy gold now 9:00"
    assert "untrusted" in survey.QUESTION and "<item>" in survey.QUESTION

    def bad(question):
        raise BadAnswer("no marks")

    assert survey.mechanism(bad, doc) == "(no answer)"


def test_the_note_keeps_only_plain_fetcher_links(tmp_path):
    found = [{"id": "a", "venue": "youtube/x", "title": "Gold | *fix*", "published": None,
              "url": "https://www.youtube.com/watch?v=a"},
             {"id": "b", "venue": "x/es", "title": "post", "published": "2026-12-02",
              "url": "javascript:alert(1)"}]
    text = survey.note(found, ["gold at the fix", "none"], "2026-12-23", "2026-12-19",
                       queued=4, blocked=2)
    assert text.startswith("---\ntype: source\n")
    assert '  - "https://www.youtube.com/watch?v=a"' in text
    assert "javascript" not in text and "Gold fix" in text and "date unknown" in text
    assert "Waiting in the queue now: 4" in text and "blocked this run: 2" in text
    assert "| x/es | 1 |" in text and "| youtube/x | 1 |" in text
    empty = survey.note([], [], "2026-12-23", "2026-12-19", queued=0, blocked=None)
    assert "Nothing new." in empty and "blocked" not in empty
