import json

from algua.futures import idea_sources as src


def _add(base, doc_id, kind="paper"):
    return src.add(base, kind=kind, venue="v", doc_id=doc_id, url="https://x", title="t",
                   published=None, text="claim")


def test_a_source_is_queued_once_even_after_it_is_used(tmp_path):
    assert _add(tmp_path, "arxiv-1")
    assert not _add(tmp_path, "arxiv-1")
    assert src.take(tmp_path, "s1")["id"] == "arxiv-1"
    assert not _add(tmp_path, "arxiv-1")
    assert src.take(tmp_path, "s2") is None


def test_take_rotates_kinds_and_untake_requeues(tmp_path):
    _add(tmp_path, "arxiv-1")
    _add(tmp_path, "arxiv-2")
    _add(tmp_path, "youtube-a", kind="video")
    first = src.take(tmp_path, "s1")
    second = src.take(tmp_path, "s2")
    assert {first["kind"], second["kind"]} == {"paper", "video"}
    src.untake(tmp_path, second["id"])
    assert src.status(tmp_path) == {"queued": 2, "used": 1, "seen": 3}


def test_video_bundle_becomes_a_dated_source(tmp_path):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "transcript.txt").write_text("buy the opening range break")
    (bundle / "metadata.json").write_text(json.dumps({"title": "ORB", "upload_date": "20261201"}))
    base = tmp_path / "sources"
    assert src.add_video(base, bundle, "https://www.youtube.com/watch?v=-AbC_1", "youtube/x")
    doc = src.take(base, "s1")
    assert (doc["id"], doc["published"], doc["kind"]) == ("youtube-abc-1", "2026-12-01", "video")


def _feed(ids):
    entries = "".join(
        f"<entry><id>http://arxiv.org/abs/{i}v1</id><title>T {i}</title>"
        f"<summary>abstract {i}</summary><published>2026-01-01T00:00:00Z</published></entry>"
        for i in ids)
    return f'<feed xmlns="http://www.w3.org/2005/Atom">{entries}</feed>'


def test_arxiv_fetch_pages_past_seen_results(tmp_path, monkeypatch):
    results = [f"2601.{n:05d}" for n in range(120)]  # 120 hits: pages of 50, 50, 20
    calls = []

    def fake_get(url, timeout=60):
        if "/html/" in url:
            raise OSError("no html")
        start = int(url.split("&start=")[1].split("&")[0])
        calls.append(start)
        return _feed(results[start:start + src.ARXIV_PAGE])

    monkeypatch.setattr(src, "_get", fake_get)
    for i in results[:55]:  # the first page and a bit are already seen
        _add(tmp_path, f"arxiv-{i}")
    sources = {"arxiv": [{"key": "arxiv/q", "query": "q", "latest": 3}]}
    assert src.fetch_arxiv(tmp_path, sources, pause=0) == {"arxiv/q": 3}
    assert calls == [0, 50]
    assert src.status(tmp_path)["queued"] == 58

    calls.clear()  # exhausting the query stops at its last short page
    sources["arxiv"][0]["latest"] = 500
    assert src.fetch_arxiv(tmp_path, sources, pause=0) == {"arxiv/q": 62}
    assert calls == [0, 50, 100]
