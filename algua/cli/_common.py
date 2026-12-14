"""Shared CLI helpers: the JSON success envelope and the ``--summary`` projection."""

from __future__ import annotations

from collections.abc import Collection


def ok(data: dict) -> dict:
    """Stamp a success payload with the ``ok: true`` discriminator.

    CLI JSON-envelope convention: every object-shaped *success* payload carries ``"ok": true`` as
    its first key, mirroring the ``{"ok": false, "error": ...}`` failure envelope (see
    ``cli.errors.json_errors`` and ``cli.main.main``). Callers that emit a JSON *array*
    (``registry list``, ``data inspect``) are the explicit exception: they stay bare arrays.
    """
    return {"ok": True, **data}


def project(payload: dict, keep: Collection[str]) -> dict:
    """Project a success payload to its decision-relevant subset for ``--summary``.

    Context-rot defense (#349): the heavy agent-facing commands emit large payloads (per-window
    or per-combo lists, deep gate diagnostics) that degrade an unattended operator's finite
    context. ``--summary`` projects to the decision-relevant scalars instead.

    Always preserves the ``ok`` discriminator and stamps ``summary: True`` so a consumer can tell
    a projected payload from a full one; keeps only the listed keys that are present. Each command
    passes its own curated keep-list (keep-lists, not drop-lists, so any future diagnostic field
    is excluded-by-default). SUCCESS PAYLOADS ONLY — the ``@json_errors`` failure envelope is
    produced by the decorator and never reaches this, so ``--summary`` can never strip ``error``.
    """
    return {k: v for k, v in payload.items() if k == "ok" or k in keep} | {"summary": True}
