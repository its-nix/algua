"""The forage -> leap inspirations queue (registry table `inspirations`, schema v55).

One row per inspiration note. The note FORMAT (id pattern, vocabularies, staged-note validation)
stays in `algua.knowledge.inspirations`; this module is the only place the queue is stored.

`frontmatter_json` holds the note's frontmatter EXCEPT `status` (a column, the only mutable
field: fresh -> used -> exhausted) and `leaps` (derived from `idea_inspirations`, so which ideas
leapt from a note is never stored twice). Frontmatter values are normalised to JSON on the way in
(`date` values become ISO strings), so `get()` returns exactly what the pre-v55 file-based
readers saw after their own JSON round-trip.
"""
from __future__ import annotations

import builtins
import json
import sqlite3
from pathlib import Path
from typing import Any

from algua.knowledge.frontmatter import render_doc
from algua.knowledge.inspirations import (
    NOTE_ID_RE,
    NOTE_STATUSES,
    SeenFile,
    read_staged_note,
    url_hash,
)
from algua.primitives.timeparse import now_iso

List = builtins.list  # `InspirationRepository.list` shadows the builtin inside the class body

#: Frontmatter keys that are not stored in `frontmatter_json`.
DERIVED_KEYS = frozenset({"status", "leaps"})
#: Frontmatter keys that are also columns; each must be a non-empty string.
COLUMN_KEYS = ("source_kind", "category", "venue", "obscurity", "source_url")


class InspirationExistsError(ValueError):
    """An inspiration with this id is already in the registry; rows are never overwritten."""


def jsonable(value: Any) -> Any:
    """`value` as it survives a JSON round-trip (dates -> ISO strings)."""
    return json.loads(json.dumps(value, default=str))


def stored_frontmatter(fm: dict[str, Any]) -> dict[str, Any]:
    """The part of a note's frontmatter kept in `frontmatter_json`."""
    return jsonable({k: v for k, v in fm.items() if k not in DERIVED_KEYS})


def row_problems(fm: dict[str, Any]) -> list[str]:
    """Why `fm` cannot be stored as a row at all (structure only, not vocabulary)."""
    problems = []
    if not isinstance(fm.get("id"), str) or not NOTE_ID_RE.match(fm["id"]):
        problems.append(f"bad inspiration id {fm.get('id')!r}")
    if fm.get("status", "fresh") not in NOTE_STATUSES:
        problems.append(f"status: {fm.get('status')}")
    problems += [f"missing: {k}" for k in COLUMN_KEYS
                 if not isinstance(fm.get(k), str) or not fm[k].strip()]
    return problems


class InspirationRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    # --- writes ------------------------------------------------------------------------------

    def insert(self, fm: dict[str, Any], body: str, *, accepted_at: str | None = None) -> str:
        """Insert a new note; refuses an existing id (InspirationExistsError)."""
        problems = row_problems(fm)
        if problems:
            raise ValueError(f"invalid inspiration: {'; '.join(problems)}")
        now = now_iso()
        note_id = str(fm["id"])
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO inspirations(id, status, source_kind, category, venue, obscurity,"
                    " source_url, frontmatter_json, body, accepted_at, updated_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (note_id, fm.get("status", "fresh"),
                     *(str(fm[k]) for k in COLUMN_KEYS),
                     json.dumps(stored_frontmatter(fm), ensure_ascii=False), body,
                     accepted_at or now, now))
        except sqlite3.IntegrityError as exc:
            if self.exists(note_id):
                raise InspirationExistsError(f"inspiration already exists: {note_id}") from exc
            raise
        return note_id

    def mark_used(self, inspiration_id: str, *, idea_id: int) -> dict[str, Any]:
        """Flip fresh -> used once an idea has leapt from the note (idempotent).

        `leaps` is derived from `idea_inspirations`, so the idea must already be linked to the
        note (the trusted import writes that link); an unlinked idea id is refused."""
        self._require(inspiration_id)
        linked = self._conn.execute(
            "SELECT 1 FROM idea_inspirations WHERE inspiration_id=? AND idea_id=?",
            (inspiration_id, idea_id)).fetchone()
        if linked is None:
            raise ValueError(
                f"idea {idea_id} is not linked to inspiration {inspiration_id}; "
                "leaps are derived from idea_inspirations")
        with self._conn:
            self._conn.execute(
                "UPDATE inspirations SET status='used', updated_at=? WHERE id=? AND status='fresh'",
                (now_iso(), inspiration_id))
        return self._require(inspiration_id)

    def mark_exhausted(self, inspiration_id: str) -> dict[str, Any]:
        """Flip status -> exhausted (idempotent)."""
        self._require(inspiration_id)
        with self._conn:
            self._conn.execute(
                "UPDATE inspirations SET status='exhausted', updated_at=?"
                " WHERE id=? AND status!='exhausted'", (now_iso(), inspiration_id))
        return self._require(inspiration_id)

    # --- reads -------------------------------------------------------------------------------

    def exists(self, inspiration_id: str) -> bool:
        return self._conn.execute(
            "SELECT 1 FROM inspirations WHERE id=?", (inspiration_id,)).fetchone() is not None

    def linked_idea_ids(self, inspiration_id: str) -> List[int]:
        return self._leaps([inspiration_id]).get(inspiration_id, [])

    def get(self, inspiration_id: str) -> dict[str, Any] | None:
        """The note's frontmatter (incl. status and derived leaps), or None."""
        found = self.get_with_body(inspiration_id)
        return None if found is None else found[0]

    def get_with_body(self, inspiration_id: str) -> tuple[dict[str, Any], str] | None:
        row = self._conn.execute(
            "SELECT id, status, frontmatter_json, body FROM inspirations WHERE id=?",
            (inspiration_id,)).fetchone()
        if row is None:
            return None
        return self._frontmatter(row, self._leaps([row[0]])), row[3]

    def list(self, *, status: str | None = None, exclude_status: str | None = None,
             source_kind: str | None = None, limit: int | None = None
             ) -> List[dict[str, Any]]:
        """Frontmatter of every note: the owner's own (`source_kind: human`) first, then newest id
        first. `status` keeps only that status; `exclude_status` drops it (the leap driver wants
        everything not yet `exhausted`); `source_kind` keeps only that kind."""
        return [fm for fm, _ in self.list_with_body(
            status=status, exclude_status=exclude_status, source_kind=source_kind, limit=limit)]

    def list_with_body(self, *, status: str | None = None, exclude_status: str | None = None,
                       source_kind: str | None = None, limit: int | None = None
                       ) -> List[tuple[dict[str, Any], str]]:
        where: List[str] = []
        params: List[Any] = []
        for clause, value in (("status = ?", status), ("status != ?", exclude_status),
                              ("source_kind = ?", source_kind)):
            if value is not None:
                where.append(clause)
                params.append(value)
        sql = "SELECT id, status, frontmatter_json, body FROM inspirations"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY (source_kind != 'human'), id DESC"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        rows = self._conn.execute(sql, params).fetchall()
        leaps = self._leaps([r[0] for r in rows])
        return [(self._frontmatter(r, leaps), r[3]) for r in rows]

    def render(self, inspiration_id: str) -> str:
        """The note as Markdown (frontmatter incl. status/leaps + body)."""
        found = self.get_with_body(inspiration_id)
        if found is None:
            raise KeyError(f"no inspiration {inspiration_id!r}")
        return render_doc(*found)

    # --- helpers -----------------------------------------------------------------------------

    def _require(self, inspiration_id: str) -> dict[str, Any]:
        fm = self.get(inspiration_id)
        if fm is None:
            raise KeyError(f"no inspiration {inspiration_id!r}")
        return fm

    def _leaps(self, ids: List[str]) -> dict[str, List[int]]:
        out: dict[str, List[int]] = {}
        if not ids:
            return out
        wanted: set[str] = set(ids)
        sql = "SELECT DISTINCT inspiration_id, idea_id FROM idea_inspirations"
        params: tuple[str, ...] = ()
        if len(ids) == 1:
            sql, params = sql + " WHERE inspiration_id = ?", (ids[0],)
        for inspiration_id, idea_id in self._conn.execute(sql + " ORDER BY idea_id",
                                                          params).fetchall():
            if inspiration_id in wanted:
                out.setdefault(inspiration_id, []).append(int(idea_id))
        return out

    @staticmethod
    def _frontmatter(row: Any, leaps: dict[str, List[int]]) -> dict[str, Any]:
        fm = json.loads(row[2])
        fm["status"] = row[1]
        fm["leaps"] = leaps.get(row[0], [])
        return dict(fm)


def accept_staged(repo: InspirationRepository, *, staged_dir: Path, seen_path: Path,
                  categories: set[str], run_stamp: str, max_notes: int) -> dict:
    """Trusted acceptance of what a forage agent staged (spec §5 policy): validate each staged
    file, INSERT the survivors and record their source URL as seen."""
    seen = SeenFile(seen_path)
    seen_hashes = seen.hashes()
    accepted: list[str] = []
    rejected: list[dict] = []
    for path in sorted(staged_dir.glob("*.md")) if staged_dir.exists() else []:
        fm, body, reasons = read_staged_note(path, categories=categories)
        if fm is not None and not reasons:
            if url_hash(str(fm["source_url"])) in seen_hashes:
                reasons.append("already seen: source_url")
            elif repo.exists(path.stem):
                reasons.append("id already exists in the registry")
            elif len(accepted) >= max_notes:
                reasons.append("max_notes reached")
        if fm is None or reasons:
            rejected.append({"file": path.name, "reasons": reasons})
            continue
        try:
            repo.insert(fm, body)
        except ValueError as exc:  # e.g. a race on the id, or a column the format allows empty
            rejected.append({"file": path.name, "reasons": [str(exc)]})
            continue
        seen.append(str(fm["source_url"]), run_stamp=run_stamp)
        seen_hashes.add(url_hash(str(fm["source_url"])))
        accepted.append(path.stem)
    return {"accepted": accepted, "rejected": rejected}
