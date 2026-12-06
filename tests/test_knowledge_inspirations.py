"""The note FORMAT (validation, URL canonicalisation) and the vault's sources registry.

Storage of the notes themselves (accept/list/mark) moved to the registry in v55; see
tests/test_registry_inspirations.py."""
from algua.config.settings import Settings
from algua.knowledge.inspirations import canonical_url, read_staged_note, validate_note
from algua.knowledge.sources_registry import SourcesRegistry

CATS = {"momentum", "mean_reversion"}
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


def _settings(tmp_path) -> Settings:
    return Settings(_env_file=None, knowledge_dir=tmp_path / "kb", data_dir=tmp_path / "data")


def test_canonical_url_strips_tracking_and_fragment():
    assert canonical_url("https://Example.com/post?utm_source=x&id=7&fbclid=1#frag") == \
        "https://example.com/post?id=7"


def test_validate_note_reports_every_problem():
    fm = {"id": "wrong", "found_at": "2026-09-08", "source_url": "https://a/b",
          "venue": "blog/a", "source_kind": "tweet", "category": "nope", "market": "mars",
          "horizon": "weekly", "mechanism": "m", "obscurity": "rare", "status": "fresh"}
    problems = validate_note(fm, stem="2026-09-08-x", categories=CATS)
    assert {"id != filename stem", "source_kind: tweet", "category: nope",
            "market: mars"} <= set(problems)


def test_sources_registry_yield_and_propose_roundtrip(tmp_path):
    s = _settings(tmp_path)
    path = s.knowledge_dir / "inspirations" / "_sources.yaml"
    path.parent.mkdir(parents=True)
    path.write_text("venues:\n- key: reddit/algotrading\n  kind: forum\n  url: https://r/x\n"
                    "  categories: [momentum]\n  added_by: human\n  added_at: 2026-09-08\n"
                    "- key: blog/quant\n  kind: blog\n  url: https://q\n"
                    "  categories: [mean_reversion]\n  added_by: human\n  added_at: 2026-09-08\n")
    reg = SourcesRegistry(s)
    reg.write_yields({"blog/quant": {"window_days": 90, "n": 6, "integrity_yield": 0.5,
                                     "walkforward_yield": 0.2, "survival_yield": 0.0,
                                     "computed_at": "2026-09-08T00:00:00+00:00"}})
    assert SourcesRegistry(s).load()[1]["yield"]["n"] == 6
    reg.propose({"key": "youtube/someone", "kind": "video", "url": "https://yt/c",
                 "categories": ["momentum"]})
    assert SourcesRegistry(s).load()[2]["added_by"] == "forage"


# --- Final fix wave (whole-branch review 2026-09-09) ---------------------------------------------


BAD_YAML = "---\nid: [unclosed\n  broken: :\n---\nbody\n"
LIST_FRONTMATTER = "---\n- a\n- b\n---\nbody\n"


def test_sources_registry_writes_are_atomic_and_locked(tmp_path):
    s = _settings(tmp_path)
    reg = SourcesRegistry(s)
    reg.propose({"key": "youtube/someone", "kind": "video", "url": "https://yt/c",
                 "categories": ["momentum"]})
    assert reg.path == s.knowledge_dir / "inspirations" / "_sources.yaml"
    assert SourcesRegistry(s).load()[0]["added_by"] == "forage"
    # No temp file is left behind by the atomic write.
    assert [p.name for p in reg.path.parent.iterdir()] == ["_sources.yaml"]


def test_sources_registry_write_yields_does_one_load_and_one_save(tmp_path, monkeypatch):
    s = _settings(tmp_path)
    reg = SourcesRegistry(s)
    for key in ("a/one", "b/two"):
        reg.propose({"key": key, "kind": "blog", "url": "https://x", "categories": ["momentum"]})

    calls = {"load": 0, "save": 0}
    real_load, real_save = SourcesRegistry.load, SourcesRegistry._save
    monkeypatch.setattr(SourcesRegistry, "load",
                        lambda self: (calls.__setitem__("load", calls["load"] + 1),
                                      real_load(self))[1])
    monkeypatch.setattr(SourcesRegistry, "_save",
                        lambda self, v: (calls.__setitem__("save", calls["save"] + 1),
                                         real_save(self, v))[1])
    reg.write_yields({"a/one": {"n": 6}, "b/two": {"n": 7}})
    assert calls == {"load": 1, "save": 1}
    loaded = {v["key"]: v.get("yield") for v in SourcesRegistry(s).load()}
    assert loaded == {"a/one": {"n": 6}, "b/two": {"n": 7}}


# --- The owner's (human) vocabulary -------------------------------------------------------------

def _human(note_id: str, category: str = "uncategorized_human") -> str:
    return (GOOD.replace("2026-09-08-quiet-turnover-drift", note_id)
                .replace("source_kind: blog", "source_kind: human")
                .replace("venue: blog/example", "venue: inbox")
                .replace("obscurity: niche", "obscurity: human")
                .replace("category: momentum", f"category: {category}"))


def test_validate_note_accepts_human_kind_and_reserved_category_only_for_human():
    from algua.knowledge.frontmatter import parse_doc
    fm, _ = parse_doc(_human("2026-11-12-inbox-buy-dips-abc123"))
    assert validate_note(fm, stem="2026-11-12-inbox-buy-dips-abc123", categories=CATS) == []
    fm["source_kind"] = "paper"
    assert "category: uncategorized_human" in validate_note(
        fm, stem="2026-11-12-inbox-buy-dips-abc123", categories=CATS)


def test_read_staged_note_rejects_owner_provenance_claims(tmp_path):
    # Only `research inbox intake` writes owner notes: a staged (web-derived) note claiming
    # `source_kind: human` or an `inbox_item_id` would let forage hijack an owner's inbox item.
    fake = tmp_path / "2026-11-12-inbox-fake-abc123.md"
    fake.write_text(_human("2026-11-12-inbox-fake-abc123"))
    claim = tmp_path / "2026-09-08-quiet-turnover-drift.md"
    claim.write_text(GOOD.replace("status: fresh", "status: fresh\ninbox_item_id: 1"))
    for path in (fake, claim):
        _, _, reasons = read_staged_note(path, categories=CATS)
        assert any("reserved for inbox intake" in r for r in reasons)


def test_read_staged_note_contains_every_bad_input(tmp_path):
    good = tmp_path / "2026-09-08-quiet-turnover-drift.md"
    good.write_text(GOOD)
    fm, body, reasons = read_staged_note(good, categories=CATS)
    assert reasons == [] and fm["venue"] == "blog/example" and "quiet ones drift" in body
    cases = {"BAD NAME.md": (GOOD, "bad filename"),
             "2026-09-08-too-big.md": (GOOD + "x" * 20000, "too large"),
             "2026-09-08-broken-yaml-note.md": (BAD_YAML, "unparseable frontmatter"),
             "2026-09-08-list-frontmatter.md": (LIST_FRONTMATTER, "unparseable frontmatter")}
    for name, (text, reason) in cases.items():
        (tmp_path / name).write_text(text)
        fm, _, reasons = read_staged_note(tmp_path / name, categories=CATS)
        assert fm is None and reason in reasons[0], name
    dangling = tmp_path / "2026-09-08-dangling-note.md"
    dangling.symlink_to(tmp_path / "does-not-exist.md")
    assert read_staged_note(dangling, categories=CATS)[2] == ["not a regular file"]
