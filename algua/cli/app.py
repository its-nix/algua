from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import typer

from algua import __version__
from algua.calendar.factory import get_calendar
from algua.config.settings import get_settings

app = typer.Typer(
    help="Algua — futures research and trading system", no_args_is_help=True
)


def emit(data: Any) -> None:
    """Print a value as indented JSON — the shared machine + human surface.

    CLI JSON-envelope convention: success payloads that are objects carry ``"ok": true`` (see
    ``cli._common.ok``); failures carry ``{"ok": false, "error": ..., "code": ...}`` where ``code``
    is a stable machine-readable identifier (see ``cli.errors`` and ``cli.main``, and
    ``docs/contracts/cli-error-envelope.md``). Commands that return a collection (``registry list``,
    ``data inspect``) emit a bare JSON array instead — the one documented exception.
    """
    typer.echo(json.dumps(data, indent=2, default=str))


@app.command()
def version() -> None:
    """Print the package version as JSON."""
    emit({"ok": True, "name": "algua", "version": __version__})


def _check(name: str, fn: Callable[[], str], *, required: bool = True) -> dict[str, Any]:
    """Run one readiness probe: ``fn`` returns a detail string on success or raises on failure."""
    try:
        detail, ok = fn(), True
    except Exception as exc:  # noqa: BLE001 - any failure is reported as a check result
        detail, ok = str(exc), False
    return {"check": name, "ok": ok, "required": required, "detail": detail}


def _calendar_detail() -> str:
    return get_calendar().code


def _data_dir_detail() -> str:
    data_dir = Path(get_settings().data_dir)
    if not data_dir.is_dir():
        raise RuntimeError(f"data_dir does not exist: {data_dir}")
    return str(data_dir)


@app.command()
def doctor() -> None:
    """Check the environment: Python version, exchange calendar and data directory.

    Exits non-zero if any required check fails.
    """
    checks: list[dict[str, Any]] = [
        {"check": "python", "ok": sys.version_info >= (3, 12),
         "required": True, "detail": sys.version.split()[0]},
        _check("calendar", _calendar_detail),
        _check("data_dir", _data_dir_detail, required=False),
    ]
    all_ok = all(c["ok"] for c in checks if c["required"])
    emit({"ok": all_ok, "checks": checks})
    raise typer.Exit(code=0 if all_ok else 1)
