"""Read the legacy Obsidian vault's unique notes as knowledge records, without writing anything.

This is the one-shot migration source for ``research knowledge import-vault``. It is pure file
parsing. The CLI composes it with ``registry.findings``, because this layer must not import the
registry.

What is unique in the vault, and so worth migrating:

* ``research-runs/*.md``: research-worker run narratives. These become ``report``
  (UNVERIFIED_WORKER).
* ``operations/*.md``: human operating records. These become ``note`` (HUMAN).
* Prose in ``strategies/<name>.md`` and ``strategies/families/<f>.md``, outside the generated
  blocks and only where it differs from the scaffold. These become ``note``.

What is NOT migrated, and why:

* ``experience/*.md`` renders ``negative_results`` rows, which are already authoritative in SQLite.
* Generated frontmatter, RESULTS/MEMBERS blocks and index pages are projections of the registry.
* ``principles/*.md`` are reviewed, versioned governance documents read by agent skills. They
  stay in git as documents, not research records.
* ``inspirations/`` is imported by ``research inspirations import-vault``.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from algua.knowledge.frontmatter import parse_doc
from algua.knowledge.templates import scaffold_family_doc, scaffold_strategy_doc

_STAMP = re.compile(r"(\d{8})-(\d{6})")
_GENERATED = re.compile(r"<!-- ALGUA:(\w+) -->.*?<!-- /ALGUA:\1 -->", re.DOTALL)
_SECTION = re.compile(r"^## (.+?)\n(.*?)(?=^## |^---\n|\Z)", re.DOTALL | re.MULTILINE)
_REPORT_LIMITATIONS = (
    "Historical research-worker narrative imported verbatim from the Obsidian vault ({path}). "
    "UNVERIFIED_WORKER evidence: metrics, snapshots and universes are as the worker reported "
    "them, not re-verified by Algua; it may predate current PIT-data, cost and gate standards; "
    "a preview-gate pass in it is not a qualification.")
_NOTE_LIMITATIONS = (
    "Prose imported from the Obsidian vault ({path}). Authorship and review state are not "
    "recorded; treat statements as context, not evidence, and verify against the cited records.")


def git_blob_id(content: bytes) -> str:
    """Git's object id for ``content``: a portable content address, verifiable in any checkout."""
    return hashlib.sha1(b"blob %d\0" % len(content) + content).hexdigest()  # noqa: S324


@dataclass
class VaultRecord:
    kind: str
    title: str
    statement: str
    limitations: str
    evidence_mode: str
    evidence_refs: list[str]
    source_path: str
    family: str | None = None
    tags: list[str] = field(default_factory=list)
    created_at: str | None = None
    strategy: str | None = None


@dataclass
class VaultScan:
    records: list[VaultRecord] = field(default_factory=list)
    skipped: list[dict[str, str]] = field(default_factory=list)


def _mtime(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(timespec="seconds")


def _stamp_time(name: str, path: Path) -> str:
    match = _STAMP.search(name)
    if match is None:
        return _mtime(path)
    try:
        return datetime.strptime(match[1] + match[2], "%Y%m%d%H%M%S").replace(
            tzinfo=UTC).isoformat(timespec="seconds")
    except ValueError:
        return _mtime(path)


def _title(body: str, fallback: str) -> str:
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()[:200] or fallback
    return fallback


def _authored_prose(body: str, scaffold_body: str) -> str:
    """The body's sections whose text differs from the scaffold, generated blocks removed."""
    template = {m[1].strip(): m[2].strip() for m in _SECTION.finditer(scaffold_body)}
    kept = []
    for match in _SECTION.finditer(_GENERATED.sub("", body)):
        heading, text = match[1].strip(), match[2].strip()
        if text and text != template.get(heading, "") and heading not in ("Results", "Members"):
            kept.append(f"## {heading}\n\n{text}")
    return "\n\n".join(kept)


def _ref(vault: Path, path: Path) -> str:
    relative = path.relative_to(vault.parent) if vault.parent in path.parents else path.name
    return f"git:{relative}@{git_blob_id(path.read_bytes())}"


def scan_vault(vault: Path) -> VaultScan:
    """Collect the vault's migratable records. Never writes, never raises on one bad file."""
    scan = VaultScan()
    if not vault.is_dir():
        scan.skipped.append({"path": str(vault), "reason": "vault directory not found"})
        return scan
    for path in sorted((vault / "research-runs").glob("*.md")):
        text = path.read_text(encoding="utf-8")
        relative = str(path.relative_to(vault))
        scan.records.append(VaultRecord(
            kind="report", title=_title(text, f"Research run {path.stem}"), statement=text,
            limitations=_REPORT_LIMITATIONS.format(path=relative),
            evidence_mode="UNVERIFIED_WORKER", evidence_refs=[_ref(vault, path)],
            source_path=relative, tags=["research-run", "vault-import"],
            created_at=_stamp_time(path.stem, path)))
    for path in sorted((vault / "operations").glob("*.md")):
        text = path.read_text(encoding="utf-8")
        relative = str(path.relative_to(vault))
        scan.records.append(VaultRecord(
            kind="note", title=_title(text, path.stem), statement=text,
            limitations=_NOTE_LIMITATIONS.format(path=relative), evidence_mode="HUMAN",
            evidence_refs=[_ref(vault, path)], source_path=relative,
            tags=["operations", "vault-import"], created_at=_mtime(path)))
    strategies = vault / "strategies"
    for path in sorted(strategies.glob("*.md")) + sorted((strategies / "families").glob("*.md")):
        if path.name.startswith("_"):
            continue  # generated index pages
        relative = str(path.relative_to(vault))
        try:
            fm, body = parse_doc(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 — one damaged doc must not stop the scan
            scan.skipped.append({"path": relative, "reason": f"unparseable: {exc}"[:200]})
            continue
        is_family = path.parent.name == "families"
        _, scaffold = parse_doc(scaffold_family_doc(path.stem) if is_family
                                else scaffold_strategy_doc(path.stem))
        prose = _authored_prose(body, scaffold)
        if not prose:
            scan.skipped.append({"path": relative, "reason": "no authored prose"})
            continue
        family = path.stem if is_family else (str(fm.get("family") or "").strip("[]") or None)
        scan.records.append(VaultRecord(
            kind="note", title=f"{'Family' if is_family else 'Strategy'} {path.stem}: "
                               "authored notes",
            statement=prose, limitations=_NOTE_LIMITATIONS.format(path=relative),
            evidence_mode="AGENT_SYNTHESIS", evidence_refs=[_ref(vault, path)],
            source_path=relative, family=family, tags=["vault-import"],
            created_at=str(fm["created"]) if fm.get("created") else _mtime(path),
            strategy=None if is_family else path.stem))
    for name, reason in (("experience", "derived from negative_results (already in SQLite)"),
                         ("principles", "governance documents stay in git"),
                         ("inspirations", "imported by `research inspirations import-vault`")):
        if (vault / name).is_dir():
            scan.skipped.append({"path": name + "/", "reason": reason})
    return scan
