"""The single trial ledger's count (``algua.trials.ledger``), checked against machine ledgers."""

from typing import Any

import typer

from algua.cli._common import ok
from algua.cli.app import emit
from algua.cli.errors import json_errors

trials_app = typer.Typer(help="The single trial ledger: every attempt, counted once.")


def _live() -> tuple[dict[str, int], list[str], dict[str, str], dict[str, str]]:
    """What the machine ledgers on this machine hold now (none are created or written)."""
    from algua.funnel.ledger import count as funnel_count
    from algua.funnel.ledger import ledger_path
    from algua.futures.idea_ledger import ledger_dir, live_count
    from algua.lab.data import lab_dir
    from algua.lab.runner import live_variants

    live: dict[str, int] = {}
    lab: list[str] = []
    read: dict[str, str] = {}
    absent: dict[str, str] = {}
    futures = live_count()
    if futures is None:
        absent["futures_ideas"] = str(ledger_dir() / "ledger.db")
    else:
        live["futures_ideas"], read["futures_ideas"] = futures[0], str(futures[1])
    funnel = funnel_count(ledger_path())
    if funnel is None:
        absent["funnel"] = str(ledger_path())
    else:
        live["funnel"], read["funnel"] = funnel, str(ledger_path())
    variants = live_variants()
    if variants is None:
        absent["lab"] = str(lab_dir() / "ledger.db")
    else:
        lab, read["lab"] = variants, str(lab_dir() / "ledger.db")
    return live, lab, read, absent


@trials_app.command("count")
@json_errors
def count(
    require: list[str] = typer.Option(
        None, "--require", help="A machine ledger that must be read here: futures_ideas, funnel "
        "or lab (repeatable). On the VPS set ALGUA_FUTURES_IDEA_DIR as the worker unit does."),
) -> None:
    """The single trial count across every research system (the lab's deflated Sharpe uses it).

    Exits non-zero with code ``ledger_not_read`` when a ``--require``d ledger is not on this
    machine, ``ledger_behind`` when one holds fewer trials than the file records (another or a
    reset copy), and ``ledger_stale`` when one holds trials the file does not record yet (the
    higher count is still reported).
    """
    from algua.trials.ledger import SOURCES
    from algua.trials.ledger import count as ledger_count

    unknown = sorted(set(require or ()) - set(SOURCES["snapshot"]))
    if unknown:
        raise ValueError(f"unknown ledger {', '.join(unknown)}; known: {SOURCES['snapshot']}")
    live, lab, read, absent = _live()
    result: dict[str, Any] = {**ledger_count(live, lab), "machine_ledgers_read": read,
                              "machine_ledgers_absent": absent}
    missing = sorted(set(require or ()) & set(absent))
    if missing:
        emit({"ok": False, "error": f"required ledger not found: {', '.join(missing)}",
              "code": "ledger_not_read", "retryable": False, **result})
        raise typer.Exit(code=1)
    if result["behind"]:
        emit({"ok": False, "error": "a machine ledger here holds fewer trials than the ledger "
              "file: another or a reset copy, whose trials may be uncounted. If it is scratch, "
              "point ALGUA_FUTURES_IDEA_DIR elsewhere. If it holds real trials, add them as a "
              "study row (docs/research/2026-12-15-single-trial-ledger.md) and move the copy "
              "out of the ledger path",
              "code": "ledger_behind", "retryable": False, **result})
        raise typer.Exit(code=1)
    if result["stale"]:
        emit({"ok": False, "error": "a machine ledger holds trials the ledger file does not "
              "record", "code": "ledger_stale", "retryable": False, **result})
        raise typer.Exit(code=1)
    emit(ok(result))
