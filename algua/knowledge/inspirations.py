"""Inspiration notes (spec 2026-09-08 §4/§5): one note per thing the web says works.

Since v55 the notes live in the registry `inspirations` table, operated by
`algua/registry/inspirations.py`. This module keeps only the note FORMAT: the id pattern, the
vocabularies, staged-note validation, URL canonicalisation and the seen-URL file. The vault's
`inspirations/` folder now holds only the human-curated `_sources.yaml` (plus any pre-v55 notes,
which `research inspirations import-vault` reads once). Imports config + knowledge only."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from algua.config.settings import Settings
from algua.knowledge.frontmatter import parse_doc

NOTE_ID_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9][a-z0-9-]{2,60}$")
SOURCE_KINDS = frozenset({"book_summary", "paper", "forum", "video", "blog", "other",
                          "human"})
MARKETS = frozenset({"us_equities", "crypto", "forex", "prediction", "any"})
HORIZONS = frozenset({"intraday", "daily", "weekly", "monthly", "event"})
OBSCURITY = frozenset({"canon", "common", "niche", "rare", "human"})
#: Category an owner inbox idea gets when it names none (or an unknown one); legal ONLY for
#: `source_kind: human` notes — leap still assigns the idea a real category.
RESERVED_HUMAN_CATEGORY = "uncategorized_human"
NOTE_STATUSES = frozenset({"fresh", "used", "exhausted"})
REQUIRED = ("id", "found_at", "source_url", "venue", "source_kind", "category", "market",
            "horizon", "mechanism", "obscurity", "status")
MAX_NOTE_BYTES = 16384
_TRACKING = re.compile(r"^(utm_.*|fbclid|gclid|mc_cid|mc_eid)$")


def inspirations_dir(settings: Settings) -> Path:
    """The vault's inspirations folder: `_sources.yaml` and the pre-v55 note files only."""
    return settings.knowledge_dir / "inspirations"


def canonical_url(url: str) -> str:
    parts = urlsplit(url.strip())
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                       if not _TRACKING.match(k)])
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, query, ""))


def url_hash(url: str) -> str:
    return hashlib.sha256(canonical_url(url).encode()).hexdigest()


def parse_note(text: str) -> tuple[dict[str, Any], str]:
    return parse_doc(text)


def validate_note(fm: dict[str, Any], *, stem: str, categories: set[str]) -> list[str]:
    problems = [f"missing: {k}" for k in REQUIRED if not fm.get(k)]
    if fm.get("id") != stem:
        problems.append("id != filename stem")
    checks = (("source_kind", SOURCE_KINDS), ("market", MARKETS), ("horizon", HORIZONS),
              ("obscurity", OBSCURITY), ("status", NOTE_STATUSES))
    for key, allowed in checks:
        if fm.get(key) and str(fm[key]) not in allowed:
            problems.append(f"{key}: {fm[key]}")
    human_reserved = (fm.get("source_kind") == "human"
                      and fm.get("category") == RESERVED_HUMAN_CATEGORY)
    if fm.get("category") and str(fm["category"]) not in categories and not human_reserved:
        problems.append(f"category: {fm['category']}")
    if fm.get("status") not in (None, "fresh"):
        problems.append("status must be fresh on acceptance")
    return problems


class SeenFile:
    def __init__(self, path: Path) -> None:
        self.path = path

    def hashes(self) -> set[str]:
        if not self.path.exists():
            return set()
        out = set()
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                out.add(json.loads(line)["hash"])
            except Exception:
                continue
        return out

    def append(self, url: str, *, run_stamp: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"hash": url_hash(url), "url": canonical_url(url),
                                "first_seen": datetime.now(UTC).isoformat(),
                                "run": run_stamp}) + "\n")


def read_staged_note(path: Path, *, categories: set[str]
                     ) -> tuple[dict[str, Any] | None, str, list[str]]:
    """Read ONE staged (model-written) note and say why it is unacceptable, if it is.

    Returns `(frontmatter, body, reasons)`; `frontmatter` is None when the file could not be
    parsed at all. Never raises for a bad note: one malformed note must not discard the good notes
    staged beside it. The file is read ONCE, so the bytes validated are the bytes stored."""
    # Early-exit BEFORE any stat/read: a dangling symlink's stat() raises FileNotFoundError, and a
    # symlink to a big file would otherwise leak that file's size into the rejection reason.
    if path.is_symlink() or not path.is_file():
        return None, "", ["not a regular file"]
    if not NOTE_ID_RE.match(path.stem):
        return None, "", [f"bad filename: {path.name}"]
    size = path.stat().st_size
    if size > MAX_NOTE_BYTES:
        return None, "", [f"too large: {size} bytes"]
    try:
        fm, body = parse_note(path.read_text(encoding="utf-8"))
        if not isinstance(fm, dict):
            raise TypeError(f"frontmatter is {type(fm).__name__}, not a mapping")
        reasons = validate_note(fm, stem=path.stem, categories=categories)
    except Exception as exc:
        return None, "", [f"unparseable frontmatter: {exc}"]
    # Owner notes are written ONLY by `research inbox intake`; staged (web-derived) notes may
    # never claim that provenance or point at an inbox item.
    if fm.get("source_kind") == "human" or "inbox_item_id" in fm:
        reasons.append("source_kind human / inbox_item_id are reserved for inbox intake")
    return fm, body, reasons
