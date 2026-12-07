"""Moving inspiration notes between the registry table and Markdown files.

`import_vault`: the one-shot, idempotent, lossless import of the pre-v55 vault notes
(`<knowledge_dir>/inspirations/*.md`). It never deletes or edits a vault file and never
overwrites a row. `export_notes`: render rows to `<dir>/<id>.md`, the leap agent's read-only
scratch copy. Neither is an authority path: the table is the queue.
"""
from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from algua.knowledge.frontmatter import render_doc
from algua.knowledge.inspirations import NOTE_ID_RE, parse_note
from algua.primitives.atomic_io import write_text_atomic
from algua.registry.inspirations import (
    DERIVED_KEYS,
    InspirationRepository,
    row_problems,
    stored_frontmatter,
)


def _accepted_at(fm: dict[str, Any], path: Path) -> str:
    """The note's `found_at` as an ISO instant, else the file's mtime."""
    found = fm.get("found_at")
    try:
        if isinstance(found, datetime):
            stamp = found
        elif isinstance(found, date):
            stamp = datetime(found.year, found.month, found.day)
        else:
            stamp = datetime.fromisoformat(str(found))
        return (stamp if stamp.tzinfo else stamp.replace(tzinfo=UTC)).isoformat()
    except (TypeError, ValueError):
        return datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat()


def _claimed_leaps(fm: dict[str, Any]) -> list[Any]:
    leaps = fm.get("leaps")
    if leaps is None:
        return []
    return list(leaps) if isinstance(leaps, list) else [leaps]


def import_vault(repo: InspirationRepository, directory: Path, *, dry_run: bool = False) -> dict:
    counts = dict.fromkeys(("scanned", "imported", "already_present", "conflict",
                            "skipped_invalid", "leaps_not_linked"), 0)
    details: list[dict[str, Any]] = []
    unlinked: list[dict[str, Any]] = []
    for path in sorted(directory.glob("*.md")) if directory.is_dir() else []:
        counts["scanned"] += 1
        try:
            if path.is_symlink() or not path.is_file():
                raise ValueError("not a regular file")
            if not NOTE_ID_RE.match(path.stem):
                raise ValueError(f"bad filename: {path.name}")
            fm, body = parse_note(path.read_text(encoding="utf-8"))
            if not isinstance(fm, dict):
                raise ValueError(f"frontmatter is {type(fm).__name__}, not a mapping")
            problems = row_problems(fm) + (["id != filename stem"]
                                           if fm.get("id") != path.stem else [])
            if problems:
                raise ValueError("; ".join(problems))
        except Exception as exc:
            counts["skipped_invalid"] += 1
            details.append({"file": path.name, "outcome": "skipped_invalid", "reason": str(exc)})
            continue
        note_id = path.stem
        missing = [i for i in _claimed_leaps(fm) if str(i) not in
                   {str(j) for j in repo.linked_idea_ids(note_id)}]
        if missing:
            counts["leaps_not_linked"] += 1
            unlinked.append({"id": note_id, "idea_ids": missing})
        existing = repo.get_with_body(note_id)
        if existing is not None:
            row_fm, row_body = existing
            same = (row_body == body and stored_frontmatter(fm)
                    == {k: v for k, v in row_fm.items() if k not in DERIVED_KEYS})
            outcome = "already_present" if same else "conflict"
            counts[outcome] += 1
            detail: dict[str, Any] = {"id": note_id, "outcome": outcome}
            vault_status = fm.get("status", "fresh")
            if row_fm["status"] != vault_status:
                detail["status"] = {"vault": vault_status, "registry": row_fm["status"]}
            details.append(detail)
            continue
        if not dry_run:
            repo.insert(fm, body, accepted_at=_accepted_at(fm, path))
        counts["imported"] += 1
    return {**counts, "dry_run": dry_run, "directory": str(directory),
            "details": details, "leaps_not_linked_notes": unlinked}


def export_notes(repo: InspirationRepository, directory: Path, *,
                 exclude_status: str | None = None) -> list[str]:
    """Write each note as `<directory>/<id>.md` (overwriting an earlier export of it)."""
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for fm, body in repo.list_with_body(exclude_status=exclude_status):
        note_id = str(fm["id"])
        if not NOTE_ID_RE.match(note_id):  # never a path component that could escape
            continue
        write_text_atomic(render_doc(fm, body), directory / f"{note_id}.md")
        written.append(note_id)
    return written
