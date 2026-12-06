import json

import pytest
from typer.testing import CliRunner

from algua.cli.main import app

runner = CliRunner()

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

RARE = """---
id: 2026-09-07-rare-one
found_at: 2026-09-07
source_url: https://example.com/rare
venue: blog/example
source_kind: blog
category: momentum
market: us_equities
horizon: weekly
mechanism: something obscure
obscurity: rare
status: fresh
---
Body.
"""

COMMON = """---
id: 2026-09-06-common-one
found_at: 2026-09-06
source_url: https://example.com/common
venue: blog/example
source_kind: blog
category: momentum
market: us_equities
horizon: weekly
mechanism: something well known
obscurity: common
status: fresh
---
Body.
"""

BAD_NAME = "BAD NAME.md"


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    monkeypatch.setenv("ALGUA_KNOWLEDGE_DIR", str(tmp_path / "kb"))
    monkeypatch.setenv("ALGUA_DATA_DIR", str(tmp_path / "data"))
    yield tmp_path


@pytest.fixture
def categories_file(tmp_path):
    p = tmp_path / "categories.txt"
    p.write_text("momentum\nmean_reversion  # some comment token counts too\n# a full comment\n")
    return p


def _run(*args):
    return runner.invoke(app, ["research", "inspirations", *args])


def _seed(*texts):
    """Insert notes straight into the registry queue (what `accept` / intake would have done)."""
    from algua.knowledge.frontmatter import parse_doc
    from algua.registry.db import registry_conn
    from algua.registry.inspirations import InspirationRepository
    with registry_conn() as conn:
        for text in texts:
            InspirationRepository(conn).insert(*parse_doc(text))


def _link(note_id, title="quiet turnover drift idea"):
    """An idea in the pool that leapt from `note_id` (what `research idea import` records)."""
    from algua.contracts.idea import (
        DataCapability,
        Horizon,
        IdeaStatus,
        Market,
        Obscurity,
        SourceType,
    )
    from algua.registry.db import registry_conn
    from algua.registry.ideas import IdeaRepository, InspirationLink
    with registry_conn() as conn:
        return IdeaRepository(conn).add(
            title=title, hypothesis=f"{title} hypothesis", family=None, tags=[],
            source_type=SourceType.INSPIRATION, source_ref=None, source_date=None,
            source_note=None, required_data=[DataCapability.OHLCV], status=IdeaStatus.OPEN,
            category="momentum", market=Market.US_EQUITIES, horizon=Horizon.DAILY,
            falsification="refuted if y", created_by_run="t",
            inspirations=[InspirationLink(note_id, "blog/example", Obscurity.NICHE)]).id


def _json(r):
    return json.loads(r.output)


def test_accept_copies_valid_and_rejects_invalid(tmp_path, categories_file):
    staged = tmp_path / "staged"
    staged.mkdir()
    (staged / "2026-09-08-quiet-turnover-drift.md").write_text(GOOD)
    (staged / BAD_NAME).write_text(GOOD)

    r = _run("accept", "--from", str(staged), "--run", "f1",
             "--categories-file", str(categories_file))
    assert r.exit_code == 0, r.output
    out = _json(r)
    assert out["ok"] is True
    assert out["accepted"] == ["2026-09-08-quiet-turnover-drift"]
    reasons = {row["file"]: row["reasons"] for row in out["rejected"]}
    assert "bad filename" in reasons[BAD_NAME][0]

    assert [n["id"] for n in _json(_run("list"))] == ["2026-09-08-quiet-turnover-drift"]
    assert not (tmp_path / "kb" / "inspirations").exists()  # the vault is never written


def test_list_rare_first_orders_by_obscurity_then_newest(tmp_path, categories_file):
    staged = tmp_path / "staged"
    staged.mkdir()
    for text in (GOOD, RARE, COMMON):
        (staged / f"{text.splitlines()[1].split(': ')[1]}.md").write_text(text)
    r = _run("accept", "--from", str(staged), "--run", "f1",
             "--categories-file", str(categories_file))
    assert r.exit_code == 0, r.output
    assert len(_json(r)["accepted"]) == 3

    r = _run("list", "--rare-first")
    assert r.exit_code == 0, r.output
    ids = [n["id"] for n in _json(r)]
    assert ids == ["2026-09-07-rare-one", "2026-09-08-quiet-turnover-drift",
                   "2026-09-06-common-one"]


def test_mark_used_then_list_status_used(tmp_path, categories_file):
    staged = tmp_path / "staged"
    staged.mkdir()
    (staged / "2026-09-08-quiet-turnover-drift.md").write_text(GOOD)
    r = _run("accept", "--from", str(staged), "--run", "f1",
             "--categories-file", str(categories_file))
    assert r.exit_code == 0, r.output

    r = _run("mark-used", "2026-09-08-quiet-turnover-drift", "--idea", "42")
    assert r.exit_code == 1 and "not linked" in _json(r)["error"]
    idea_id = _link("2026-09-08-quiet-turnover-drift")

    r = _run("mark-used", "2026-09-08-quiet-turnover-drift", "--idea", str(idea_id))
    assert r.exit_code == 0, r.output
    assert _json(r)["leaps"] == [idea_id]

    r = _run("list", "--status", "used")
    assert r.exit_code == 0, r.output
    (note,) = _json(r)
    assert note["id"] == "2026-09-08-quiet-turnover-drift" and note["leaps"] == [idea_id]


def test_mark_exhausted(tmp_path, categories_file):
    staged = tmp_path / "staged"
    staged.mkdir()
    (staged / "2026-09-08-quiet-turnover-drift.md").write_text(GOOD)
    r = _run("accept", "--from", str(staged), "--run", "f1",
             "--categories-file", str(categories_file))
    assert r.exit_code == 0, r.output

    r = _run("mark-exhausted", "2026-09-08-quiet-turnover-drift")
    assert r.exit_code == 0, r.output
    assert _json(r)["status"] == "exhausted"

    r = _run("list", "--status", "exhausted")
    assert r.exit_code == 0, r.output
    assert len(_json(r)) == 1


def test_propose_validates_and_writes_sources_registry(tmp_path, categories_file):
    r = _run("propose", "--key", "youtube/someone", "--kind", "video",
             "--url", "https://yt/c", "--categories", "momentum",
             "--categories-file", str(categories_file))
    assert r.exit_code == 0, r.output
    out = _json(r)
    assert out["key"] == "youtube/someone"

    sources = tmp_path / "kb" / "inspirations" / "_sources.yaml"
    assert sources.exists()
    text = sources.read_text()
    assert "youtube/someone" in text and "added_by: forage" in text


def test_propose_rejects_unknown_category(categories_file):
    r = _run("propose", "--key", "youtube/someone", "--kind", "video",
             "--url", "https://yt/c", "--categories", "not_a_category",
             "--categories-file", str(categories_file))
    assert r.exit_code == 1
    assert _json(r)["ok"] is False


def test_propose_rejects_bad_kind(categories_file):
    r = _run("propose", "--key", "youtube/someone", "--kind", "tweet",
             "--url", "https://yt/c", "--categories", "momentum",
             "--categories-file", str(categories_file))
    assert r.exit_code == 1
    assert _json(r)["ok"] is False


def test_propose_rejects_non_https_url(categories_file):
    r = _run("propose", "--key", "youtube/someone", "--kind", "video",
             "--url", "http://yt/c", "--categories", "momentum",
             "--categories-file", str(categories_file))
    assert r.exit_code == 1
    assert _json(r)["ok"] is False


def test_write_yield_from_scorecard_file(tmp_path):
    # Seed the sources registry directly (write-yield only updates an existing venue row).
    from algua.config.settings import get_settings
    from algua.knowledge.sources_registry import SourcesRegistry
    settings = get_settings()
    SourcesRegistry(settings).propose(
        {"key": "blog/quant", "kind": "blog", "url": "https://q", "categories": ["momentum"]})

    scorecard = tmp_path / "scorecard.json"
    scorecard.write_text(json.dumps({
        "ok": True, "days": 90, "min_n_for_rates": 5,
        "by_venue": {
            "blog/quant": {"n": 6, "integrity_yield": 0.5, "walkforward_yield": 0.2,
                           "survival_yield": 0.0},
            "too/thin": {"n": 2, "integrity_yield": None, "walkforward_yield": None,
                        "survival_yield": None},
        },
    }))

    r = _run("write-yield", "--from-scorecard", str(scorecard))
    assert r.exit_code == 0, r.output
    out = _json(r)
    assert out["updated"] == ["blog/quant"]

    venues = SourcesRegistry(settings).load()
    (quant,) = [v for v in venues if v["key"] == "blog/quant"]
    assert quant["yield"]["n"] == 6 and quant["yield"]["window_days"] == 90


def test_list_exclude_status_combines_with_rare_first_and_limit(tmp_path, categories_file):
    # What leap reads: EVERY non-exhausted note (a `used` note may still hold another
    # hypothesis), rare first, capped. `--exclude-status` is the flag that makes that expressible.
    staged = tmp_path / "staged"
    staged.mkdir()
    for text in (GOOD, RARE, COMMON):
        (staged / f"{text.splitlines()[1].split(': ')[1]}.md").write_text(text)
    r = _run("accept", "--from", str(staged), "--run", "f1",
             "--categories-file", str(categories_file))
    assert r.exit_code == 0, r.output
    idea_id = _link("2026-09-08-quiet-turnover-drift")
    assert _run("mark-used", "2026-09-08-quiet-turnover-drift", "--idea",
                str(idea_id)).exit_code == 0
    assert _run("mark-exhausted", "2026-09-07-rare-one").exit_code == 0

    r = _run("list", "--exclude-status", "exhausted", "--rare-first", "--limit", "20")
    assert r.exit_code == 0, r.output
    ids = [n["id"] for n in _json(r)]
    assert ids == ["2026-09-08-quiet-turnover-drift", "2026-09-06-common-one"]

    r = _run("list", "--exclude-status", "exhausted", "--limit", "1")
    assert r.exit_code == 0, r.output
    assert [n["id"] for n in _json(r)] == ["2026-09-08-quiet-turnover-drift"]

    # A contradictory pair fails closed rather than silently returning nothing.
    r = _run("list", "--status", "fresh", "--exclude-status", "fresh")
    assert r.exit_code == 1
    assert _json(r)["ok"] is False


def test_cli_list_source_kind_flag(tmp_path):
    human = (GOOD.replace("2026-09-08-quiet-turnover-drift", "2026-09-09-inbox-mine-abc123")
                 .replace("source_kind: blog", "source_kind: human")
                 .replace("obscurity: niche", "obscurity: human"))
    _seed(GOOD, human)
    r = _run("list", "--source-kind", "human")
    assert r.exit_code == 0, r.output
    assert [n["id"] for n in _json(r)] == ["2026-09-09-inbox-mine-abc123"]


def test_cli_list_found_since_bounds_by_found_at(tmp_path):
    """Review I7: the leap depth-gate bypass only counts RECENT owner ideas, so one the critic
    rejected (it stays fresh) cannot keep bypassing the gate forever."""
    for note_id, found in (("2026-11-01-inbox-old-aaaaaa", "2026-11-01"),
                           ("2026-11-11-inbox-new-bbbbbb", "2026-11-11")):
        _seed(GOOD.replace("2026-09-08-quiet-turnover-drift", note_id)
                  .replace("found_at: 2026-09-08", f"found_at: {found}")
                  .replace("source_kind: blog", "source_kind: human"))
    r = _run("list", "--source-kind", "human", "--found-since", "2026-11-10")
    assert r.exit_code == 0, r.output
    assert [n["id"] for n in _json(r)] == ["2026-11-11-inbox-new-bbbbbb"]


def test_import_vault_then_export_roundtrip(tmp_path):
    vault = tmp_path / "kb" / "inspirations"
    vault.mkdir(parents=True)
    (vault / "2026-09-08-quiet-turnover-drift.md").write_text(GOOD)
    (vault / "2026-09-07-rare-one.md").write_text(
        RARE.replace("status: fresh", "status: exhausted"))
    (vault / "_sources.yaml").write_text("venues: []\n")

    r = _run("import-vault", "--dry-run")
    assert r.exit_code == 0, r.output
    assert _json(r)["imported"] == 2 and _json(_run("list")) == []

    r = _run("import-vault")
    assert r.exit_code == 0, r.output
    assert (_json(r)["imported"], _json(r)["scanned"]) == (2, 2)
    r = _run("import-vault")
    assert (_json(r)["imported"], _json(r)["already_present"]) == (0, 2)
    assert {n["id"]: n["status"] for n in _json(_run("list"))} == {
        "2026-09-08-quiet-turnover-drift": "fresh", "2026-09-07-rare-one": "exhausted"}

    out = tmp_path / "scratch"
    r = _run("export", "--dir", str(out), "--exclude-status", "exhausted")
    assert r.exit_code == 0, r.output
    assert _json(r)["exported"] == ["2026-09-08-quiet-turnover-drift"]
    assert "quiet ones drift" in (out / "2026-09-08-quiet-turnover-drift.md").read_text()
    assert _run("export", "--dir", str(out), "--exclude-status", "bogus").exit_code == 1
