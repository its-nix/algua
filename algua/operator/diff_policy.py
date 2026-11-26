"""Restrict autonomous research merge-back to strategy and knowledge-base artifacts.

* **Object-mode guard (C5)** — symlinks (``120000``), gitlinks (``160000``), and unknown modes are
  denied (a symlink under ``algua/strategies/`` could point at ``../registry/store.py``); an exec
  bit on a ``.py`` strategy file is denied (strategy artifacts are non-executable data).
* **Rename/copy dual-path guard (R5)** — a rename/copy is evaluated against BOTH its source and
  destination, so ``git mv store.py algua/strategies/foo/store.py`` (denied source dodged by a
  destination-only view) and ``cp store.py -> allowlisted dest`` are both rejected.
* **Path canonicalization (C5)** — NFC-normalize, reject ``..``/absolute/``.git`` segments, and
  match case-folded, so a Unicode/case trick cannot present a denied path as allowlisted.
"""

from __future__ import annotations

import posixpath
import unicodedata
from dataclasses import dataclass

# Regular git blob modes. Anything else (symlink 120000, gitlink 160000, unknown) is denied.
_REGULAR_MODES = frozenset({"100644", "100755"})

# This approved strategy supplies symbol authority and is outside research write scope.
_RESERVED_STRATEGY = "algua/strategies/momentum/midcap_weekly_momentum_smoke.py"

# Allowlist: strategy artifacts + kb docs. Canonical (case-folded) prefixes/suffix rules.
_ALLOW_STRATEGY_PREFIX = "algua/strategies/"
_ALLOW_KB_PREFIX = "algua-kb/"


@dataclass(frozen=True)
class DiffEntry:
    """One ``git diff --raw -M -C`` entry.

    ``mode`` is the POST-image (destination) git mode (e.g. ``100644``; ``000000`` for a deletion).
    ``change_type`` is the raw status letter (``A`` add, ``M`` modify, ``D`` delete, ``R`` rename,
    ``C`` copy, ``T`` type-change). ``old_path`` is the source for renames/copies (else None or the
    same as ``new_path``); ``new_path`` is the destination (the surviving path).
    """

    mode: str
    change_type: str
    old_path: str | None
    new_path: str


@dataclass(frozen=True)
class DiffPolicyResult:
    """Verdict over a full change set. ``ok`` is True iff EVERY entry passed; ``rejected`` lists the
    ``(path, reason)`` pairs that failed (empty iff ``ok``)."""

    ok: bool
    rejected: tuple[tuple[str, str], ...]


def _canonicalize(path: str) -> str | None:
    """NFC-normalize + case-fold ``path``, rejecting traversal/absolute/``.git`` tricks.

    Returns the canonical (case-folded, forward-slash) path, or None if the path is unsafe or does
    not round-trip through normalization (a homoglyph/encoding attack).
    """
    if not path:
        return None
    nfc = unicodedata.normalize("NFC", path)
    if nfc != path:
        # A non-NFC input (NFD homoglyph, etc.) — refuse rather than silently normalize a path that
        # presented differently to a human reviewer.
        return None
    if path.startswith("/") or path.startswith("\\"):
        return None
    norm = path.replace("\\", "/")
    parts = norm.split("/")
    if any(seg.casefold() in ("..", ".git") for seg in parts):
        return None
    # posixpath.normpath collapses redundant separators; reject if it changes the segment structure
    # (a further traversal-smuggling guard).
    collapsed = posixpath.normpath(norm)
    if collapsed != norm or collapsed.startswith("/") or collapsed.startswith(".."):
        return None
    return collapsed.casefold()


def _is_allowed(canon: str) -> bool:
    if canon.startswith(_ALLOW_KB_PREFIX):
        return True
    if canon.startswith(_ALLOW_STRATEGY_PREFIX) and canon.endswith(".py"):
        # algua/strategies/<family>/<file>.py — require a family segment (not a top-level file).
        rest = canon[len(_ALLOW_STRATEGY_PREFIX):]
        # A module name cannot become a directory containing worker-authored code.
        return "/" in rest and not any(part.endswith(".py") for part in rest.split("/")[:-1])
    return False


def _check_path(path: str) -> tuple[bool, str]:
    """Allow/deny a single canonicalized-or-raw path. Returns ``(ok, reason)``."""
    canon = _canonicalize(path)
    if canon is None:
        return False, f"non-canonical path: {path!r}"
    if canon == _RESERVED_STRATEGY:
        return False, f"denylisted path: {path!r}"
    if not _is_allowed(canon):
        return False, f"outside allowlist (algua/strategies/<family>/**.py, algua-kb/**): {path!r}"
    return True, ""


def evaluate_diff(entries: list[DiffEntry]) -> DiffPolicyResult:
    """Hard allow/deny gate over a full change set. Rejects on the first problem PER entry but
    accumulates all rejected entries, so the caller sees every reason."""
    rejected: list[tuple[str, str]] = []

    for e in entries:
        label = e.new_path or e.old_path or "<unknown>"

        # Deletions are never permitted: a strategy branch ADDS on-main strategy code, it never
        # removes it, and deleting a denylisted path is obviously out too.
        if e.change_type.startswith("D"):
            rejected.append((label, "deletion is not permitted"))
            continue

        # Object-mode guard (C5): only regular blobs; no symlink/gitlink/unknown mode; no exec .py.
        if e.mode not in _REGULAR_MODES:
            rejected.append((label, f"non-regular git mode {e.mode!r} (symlink/gitlink/unknown)"))
            continue
        if e.mode == "100755" and (e.new_path or "").casefold().endswith(".py"):
            rejected.append((label, "executable bit on a .py strategy artifact"))
            continue

        # Rename/copy dual-path guard (R5): evaluate BOTH source and destination.
        paths_to_check = [e.new_path]
        if e.change_type.startswith(("R", "C")) and e.old_path is not None:
            paths_to_check.append(e.old_path)

        entry_ok = True
        for p in paths_to_check:
            if p is None:
                continue
            ok, reason = _check_path(p)
            if not ok:
                rejected.append((p, reason))
                entry_ok = False
        if not entry_ok:
            continue

    return DiffPolicyResult(ok=not rejected, rejected=tuple(rejected))
