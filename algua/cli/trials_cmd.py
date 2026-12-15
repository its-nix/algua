"""The single trial ledger's count (``algua.trials.ledger``), checked against machine ledgers."""

import sqlite3
from pathlib import Path
from typing import Any

import typer

from algua.cli._common import ok
from algua.cli.app import emit
from algua.cli.errors import json_errors

trials_app = typer.Typer(help="The single trial ledger: every attempt, counted once.")


def _read_only(path: Path) -> sqlite3.Connection | None:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True) if path.exists() else None


def _live() -> tuple[dict[str, int], list[str], dict[str, Any]]:
    """What the machine ledgers on this machine hold now (none are created or written)."""
    from algua.futures.idea_ledger import ledger_dir, trial_count
    from algua.lab.data import lab_dir

    live, lab, read = {}, [], {}
    con = _read_only(ledger_dir() / "ledger.db")
    if con is not None:
        live["futures_ideas"] = trial_count(con)
        read["futures_ideas"] = str(ledger_dir() / "ledger.db")
    con = _read_only(lab_dir() / "ledger.db")
    if con is not None:
        lab = [r[0] for r in con.execute("select variant from trials")]
        read["lab"] = str(lab_dir() / "ledger.db")
    return live, lab, read


@trials_app.command("count")
@json_errors
def count() -> None:
    """The global trial count every pass bar uses.

    Exits non-zero with code ``ledger_stale`` when a machine ledger here holds trials the
    repository file does not record yet (the higher count is still reported).
    """
    from algua.trials.ledger import count as ledger_count

    live, lab, read = _live()
    result = {**ledger_count(live, lab), "machine_ledgers_read": read}
    if not result["stale"]:
        emit(ok(result))
        return
    emit({"ok": False, "error": "a machine ledger holds trials the ledger file does not record",
          "code": "ledger_stale", "retryable": False, **result})
    raise typer.Exit(code=1)
