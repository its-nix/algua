from __future__ import annotations

import sys

# Typer vendors a private Click fork (typer._click); UsageError lives there and does NOT inherit
# from public click.exceptions. Exit/Abort are typer's own public classes (typer.exceptions; since
# 0.28 they are no longer in typer._click.exceptions). We pin Typer tightly (see pyproject.toml);
# the smoke tests in tests/test_cli_main.py exercise every except branch of main() and act as the
# contract-break detector if the Typer version is ever bumped.
from typer import Abort as _TyperAbort
from typer import Exit as _TyperExit
from typer._click import exceptions as _click_exc
from typer.main import get_command

from algua.cli import (  # noqa: F401 - imports register subcommands
    data_cmd,
    funnel_cmd,
    futures_cmd,
    futures_research_cmd,
    lab_cmd,
    mes_history_cmd,
    study_cmd,
    trials_cmd,
)
from algua.cli.app import app, emit
from algua.cli.errors import error_envelope, is_retryable

# Composition root: sub-apps are mounted HERE so no cli command module imports a sibling.
data_cmd.data_app.add_typer(mes_history_cmd.history_app)
# futures_research_cmd (idea ledger, screen calibration, sources) keeps its `algua futures` paths.
futures_cmd.futures_app.add_typer(futures_research_cmd.research_app)
app.add_typer(futures_cmd.futures_app, name="futures")
app.add_typer(funnel_cmd.funnel_app, name="funnel")
app.add_typer(lab_cmd.lab_app, name="lab")
app.add_typer(study_cmd.study_app, name="study")
app.add_typer(trials_cmd.trials_app, name="trials")

__all__ = ["app", "main"]


def main(args: list[str] | None = None) -> None:
    """Console-script entry point.

    Runs the Typer app with ``standalone_mode=False`` so Click argument-parse errors (bad option
    types, unknown options, missing arguments) are rendered as JSON ``{ok: false}`` instead of Rich
    usage text. Command-body errors are already JSON-rendered by the ``json_errors`` decorator.
    """
    from algua.observability import configure_logging

    configure_logging()
    command = get_command(app)
    try:
        result = command.main(args=args, prog_name="algua", standalone_mode=False)
    except _click_exc.UsageError as exc:
        msg = exc.format_message()
        code = "usage_error"
        emit({"ok": False, "error": msg, "code": code, "retryable": is_retryable(code)})
        sys.exit(1)
    except _TyperExit as exc:  # raised by typer.Exit / json_errors
        sys.exit(exc.exit_code)
    except _TyperAbort:
        code = "aborted"
        emit({"ok": False, "error": "aborted", "code": code, "retryable": is_retryable(code)})
        sys.exit(1)
    except Exception as exc:  # noqa: BLE001 - last-resort net: any exception escaping an UNDECORATED
        # command body, the Typer callback, or arg parsing still renders as the JSON error envelope
        # (never a raw traceback), so an agent's stdout parser is never broken (issue #337). Exit/
        # UsageError/Abort are caught above (no double-emit); SystemExit/KeyboardInterrupt are
        # BaseException and pass straight through. The envelope reuses the shared seam (DRY).
        emit(error_envelope(exc))
        sys.exit(1)
    if isinstance(result, int) and result != 0:
        sys.exit(result)
    sys.exit(0)
