"""`research inspirations` — the CLI over the registry `inspirations` queue (spec 2026-09-08
§4/§5; table since v55). Thin typer wrappers: note validation lives in
`algua.knowledge.inspirations`, storage in `algua.registry.inspirations`; this module only parses
flags, resolves the categories file, and shapes the JSON envelope. The vault's `inspirations/`
folder keeps only the sources registry (`_sources.yaml`, `propose` / `write-yield`).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import typer

from algua.cli._common import ok
from algua.cli.app import emit
from algua.cli.errors import json_errors
from algua.config.settings import get_settings
from algua.knowledge.inspirations import (
    NOTE_STATUSES,
    SOURCE_KINDS,
    inspirations_dir,
    parse_note,
)
from algua.knowledge.sources_registry import SourcesRegistry
from algua.operator.research_profile import load_research_profile
from algua.operator.source_recipe import assess_recipe
from algua.primitives.timeparse import now_iso
from algua.registry.db import registry_conn
from algua.registry.inspirations import InspirationRepository, accept_staged
from algua.registry.inspirations_transfer import export_notes, import_vault
from algua.research.categories import categories_file_default, load_categories
from algua.tracking.bounded_local_read import read_local_file

inspirations_app = typer.Typer(
    help="Inspirations queue (registry): accept forage notes, browse/export them, mark them "
         "leapt/exhausted, import pre-v55 vault notes, and curate the sources registry.",
    no_args_is_help=True,
)

_KEY_RE = re.compile(r"^[a-z0-9_]+/[A-Za-z0-9_.-]+$")
_OBSCURITY_RANK = {"human": -1, "rare": 0, "niche": 1, "common": 2, "canon": 3}
_MIN_VENUE_N = 5


def _categories(categories_file: Path | None) -> set[str]:
    """The legal category slugs — ONE reader (`algua.research.categories`) shared with the idea
    pool's own validation, so a slug can never be legal in one lane and unknown in another."""
    if categories_file is None:
        return set(load_categories(categories_file_default()))
    path = (categories_file if categories_file.is_absolute()
            else categories_file_default().parent.parent / categories_file)
    return set(load_categories(path))


@inspirations_app.command("accept")
@json_errors
def accept(
    from_dir: Path = typer.Option(
        ..., "--from", exists=True, file_okay=False, help="staged notes directory"),
    run: str = typer.Option(..., "--run", help="run stamp recorded in the seen file"),
    max_notes: int = typer.Option(50, "--max", min=1, help="max notes accepted this run"),
    categories_file: Path = typer.Option(
        None, "--categories-file", help="default: .opencode/categories.txt at the repo root"),
    seen_file: Path = typer.Option(
        None, "--seen-file", help="default: <data_dir>/inspirations-seen.jsonl"),
) -> None:
    """Trusted acceptance of what a forage agent staged: validate, insert into the registry, and
    record the source URL as seen. Never touches a note the forage agent didn't stage this run."""
    settings = get_settings()
    categories = _categories(categories_file)
    seen_path = seen_file if seen_file is not None else (
        settings.data_dir / "inspirations-seen.jsonl")
    with registry_conn() as conn:
        result = accept_staged(
            InspirationRepository(conn), staged_dir=from_dir, seen_path=seen_path,
            categories=categories, run_stamp=run, max_notes=max_notes)
    try:
        profile = load_research_profile(settings.data_dir)
    except Exception:
        profile = None  # Advisory fit must never discard an otherwise accepted source note.
        result["recipe_fit"] = None
    if profile is not None:
        fit: dict = {"feasible": [], "blocked": [], "unknown": [],
                     "scope": "declared_source_recipe_only", "authority": "none"}
        for identity in result["accepted"]:
            try:
                raw = read_local_file(from_dir / f"{identity}.md", root=from_dir.absolute(),
                                      max_bytes=16384)
                fm, _ = parse_note(raw.decode())
                status = assess_recipe(fm.get("pilot_recipe"), profile)["status"]
                if not isinstance(status, str) or status not in {"feasible", "blocked", "unknown"}:
                    status = "unknown"
            except Exception:
                status = "unknown"
            fit[status].append(identity)
        result["recipe_fit"] = fit
    emit(ok(result))


@inspirations_app.command("list")
@json_errors
def list_cmd(
    status: str = typer.Option(None, "--status", help="filter: fresh | used | exhausted"),
    exclude_status: str = typer.Option(
        None, "--exclude-status", help="drop notes with this status (e.g. exhausted)"),
    limit: int = typer.Option(None, "--limit", min=1, help="cap after any sort"),
    rare_first: bool = typer.Option(
        False, "--rare-first", help="sort rare>niche>common>canon, then newest id first"),
    source_kind: str = typer.Option(
        None, "--source-kind", help="keep only this source kind (e.g. human)"),
    found_since: str = typer.Option(
        None, "--found-since", help="keep only notes with found_at >= this YYYY-MM-DD"),
) -> None:
    """Bare JSON array of frontmatter dicts (collection convention).

    `--exclude-status exhausted` is what the leap driver reads: a `used` note may still hold
    another hypothesis, so leaping only from `fresh` starved leap of material after one pass."""
    if status is not None and exclude_status is not None and status == exclude_status:
        raise ValueError(
            f"--status {status} and --exclude-status {exclude_status} contradict each other")
    if found_since is not None and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", found_since):
        raise ValueError(f"--found-since {found_since!r} must be YYYY-MM-DD")
    whole = rare_first or found_since is not None  # filter/sort BEFORE applying the limit
    with registry_conn() as conn:
        notes = InspirationRepository(conn).list(
            status=status, exclude_status=exclude_status, limit=None if whole else limit,
            source_kind=source_kind)
    if found_since is not None:
        notes = [n for n in notes if str(n.get("found_at") or "")[:10] >= found_since]
    if rare_first:
        notes.sort(key=lambda n: str(n.get("id") or ""), reverse=True)
        notes.sort(key=lambda n: _OBSCURITY_RANK.get(
            str(n.get("obscurity")), len(_OBSCURITY_RANK)))
    if whole and limit is not None:
        notes = notes[:limit]
    emit(notes)


@inspirations_app.command("mark-used")
@json_errors
def mark_used_cmd(
    inspiration_id: str = typer.Argument(..., metavar="ID"),
    idea: int = typer.Option(..., "--idea", help="idea id this note leapt into"),
) -> None:
    """Trusted leap-driver edit: flip fresh -> used. The idea must already be linked to the note
    (`leaps` is derived from the idea pool's inspiration links)."""
    with registry_conn() as conn:
        fm = InspirationRepository(conn).mark_used(inspiration_id, idea_id=idea)
    emit(ok(fm))


@inspirations_app.command("mark-exhausted")
@json_errors
def mark_exhausted_cmd(inspiration_id: str = typer.Argument(..., metavar="ID")) -> None:
    """Trusted leap-driver edit: flip status -> exhausted (no more leaps to try)."""
    with registry_conn() as conn:
        fm = InspirationRepository(conn).mark_exhausted(inspiration_id)
    emit(ok(fm))


def _status_option(value: str | None) -> str | None:
    if value is not None and value not in NOTE_STATUSES:
        raise ValueError(f"invalid status {value!r}: must be one of {sorted(NOTE_STATUSES)}")
    return value


@inspirations_app.command("export")
@json_errors
def export_cmd(
    directory: Path = typer.Option(..., "--dir", file_okay=False, help="destination folder"),
    exclude_status: str = typer.Option(
        None, "--exclude-status", help="skip notes with this status (e.g. exhausted)"),
) -> None:
    """Render notes as `<dir>/<id>.md` — a read-only scratch copy (e.g. for the leap agent)."""
    with registry_conn() as conn:
        written = export_notes(InspirationRepository(conn), directory,
                               exclude_status=_status_option(exclude_status))
    emit(ok({"directory": str(directory), "exported": written}))


@inspirations_app.command("import-vault")
@json_errors
def import_vault_cmd(
    directory: Path = typer.Option(
        None, "--dir", file_okay=False, help="default: <knowledge_dir>/inspirations"),
    dry_run: bool = typer.Option(False, "--dry-run", help="report only; write nothing"),
) -> None:
    """One-shot, idempotent import of pre-v55 vault notes. Never edits/deletes a vault file or
    overwrites a row: differing content is reported as `conflict`."""
    source = directory if directory is not None else inspirations_dir(get_settings())
    with registry_conn() as conn:
        result = import_vault(InspirationRepository(conn), source, dry_run=dry_run)
    emit(ok(result))


@inspirations_app.command("propose")
@json_errors
def propose(
    key: str = typer.Option(..., "--key", help="venue key, e.g. blog/example"),
    kind: str = typer.Option(..., "--kind", help="one of the six source kinds"),
    url: str = typer.Option(..., "--url", help="https:// venue URL"),
    categories: str = typer.Option(..., "--categories", help="comma-separated category slugs"),
    categories_file: Path = typer.Option(
        None, "--categories-file", help="default: .opencode/categories.txt at the repo root"),
) -> None:
    """Propose a new venue into the sources registry (a no-op if the key already exists)."""
    if not _KEY_RE.match(key):
        raise ValueError(f"invalid key {key!r}: must match {_KEY_RE.pattern!r}")
    if kind not in SOURCE_KINDS:
        raise ValueError(f"invalid kind {kind!r}: must be one of {sorted(SOURCE_KINDS)}")
    if not url.startswith("https://"):
        raise ValueError(f"invalid url {url!r}: must start with https://")
    cats = [c.strip() for c in categories.split(",") if c.strip()]
    allowed = _categories(categories_file)
    unknown = sorted(set(cats) - allowed)
    if unknown:
        raise ValueError(f"unknown categories: {unknown}")

    settings = get_settings()
    registry = SourcesRegistry(settings)
    registry.propose({"key": key, "kind": kind, "url": url, "categories": cats})
    emit(ok({"key": key, "kind": kind, "url": url, "categories": cats}))


@inspirations_app.command("write-yield")
@json_errors
def write_yield_cmd(
    from_scorecard: str = typer.Option(
        ..., "--from-scorecard", help="path to a `research idea scorecard` JSON payload, or -"),
) -> None:
    """Feed `research idea scorecard`'s per-venue yields back into the sources registry: every
    `by_venue` key with `n >= 5` observations gets a fresh yield row."""
    raw = sys.stdin.read() if from_scorecard == "-" else Path(from_scorecard).read_text(
        encoding="utf-8")
    data = json.loads(raw)
    days = data.get("days")
    computed_at = now_iso()

    yields = {
        venue_key: {
            "window_days": days,
            "n": stats["n"],
            "integrity_yield": stats.get("integrity_yield"),
            "walkforward_yield": stats.get("walkforward_yield"),
            "survival_yield": stats.get("survival_yield"),
            "computed_at": computed_at,
        }
        for venue_key, stats in (data.get("by_venue") or {}).items()
        if (stats or {}).get("n", 0) >= _MIN_VENUE_N
    }
    # ONE load + ONE save for every venue (a per-venue write re-read and rewrote the whole file
    # once per key, and left the file briefly half-updated between them).
    settings = get_settings()
    SourcesRegistry(settings).write_yields(yields)
    emit(ok({"updated": sorted(yields)}))
