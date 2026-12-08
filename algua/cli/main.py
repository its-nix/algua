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
    audit_cmd,
    backtest_cmd,
    capped_live_cmd,
    data_cmd,
    data_refresh_cmd,
    deployment_cmd,
    fleet_cmd,
    futures_cmd,
    futures_research_cmd,
    handoff_cmd,
    idea_cmd,
    idea_ops_cmd,
    inbox_cmd,
    inspirations_cmd,
    knowledge_cmd,
    lab_cmd,
    live_cmd,
    mes_history_cmd,
    model_cmd,
    negative_cmd,
    operator_cmd,
    ops_cmd,
    paper_cmd,
    portfolio_cmd,
    registry_cmd,
    research_batch_cmd,
    research_cmd,
    research_memory_cmd,
    research_ready_cmd,
    risk_cmd,
    runs_cmd,
    sharadar_cmd,
    source_cmd,
    strategy_cmd,
    vendor_check_cmd,
)
from algua.cli.app import app, emit
from algua.cli.errors import error_envelope, is_retryable

# Composition root: mount idea_app under research_app HERE (not inside idea_cmd) so no cli command
# module imports a sibling. Typer builds the command tree lazily at get_command(app) inside main(),
# so this only needs to run before that call. MUST stay after the `from algua.cli import (…)` block.
# research_batch_cmd (the `run-all` batch worker, #326) is likewise mounted here — it imports the
# reusable task bodies from backtest_cmd/research_cmd, so mounting at the composition root keeps
# those listed command modules free of any sibling import.
live_cmd.live_app.add_typer(capped_live_cmd.capped_live_app)
paper_cmd.paper_app.add_typer(handoff_cmd.handoff_app)
research_cmd.research_app.add_typer(idea_cmd.idea_app, name="idea")
# idea_ops_cmd carries the driver-facing claim/record-outcome/link/depth/refuted/import/
# reclassify/scorecard commands (spec 2026-09-08 §7); merged flat (no `name=`) onto idea_app,
# the same idiom data_refresh_cmd.refresh_app uses onto data_app below, so idea_cmd never
# imports its sibling.
idea_cmd.idea_app.add_typer(idea_ops_cmd.idea_ops_app)
research_cmd.research_app.add_typer(negative_cmd.log_app, name="log")
research_cmd.research_app.add_typer(inspirations_cmd.inspirations_app, name="inspirations")
research_cmd.research_app.add_typer(inbox_cmd.inbox_app, name="inbox")
research_cmd.research_app.add_typer(research_batch_cmd.run_all_app, name="run-all")
research_cmd.research_app.command('ready')(research_ready_cmd.ready)
research_cmd.research_app.add_typer(research_memory_cmd.memory_app, name="memory")
research_cmd.research_app.add_typer(knowledge_cmd.knowledge_app, name="knowledge")
research_cmd.research_app.add_typer(source_cmd.source_app, name="sources")
# data_refresh_cmd.refresh_app carries only `refresh-bars`; merged flat (no `name=`) onto
# data_app so `algua data refresh-bars ...` is unchanged while data_refresh_cmd never imports
# data_cmd (#556 review finding 2).
data_cmd.data_app.add_typer(data_refresh_cmd.refresh_app)
data_cmd.data_app.add_typer(mes_history_cmd.history_app)
data_cmd.data_app.add_typer(vendor_check_cmd.vendor_check_app)
data_cmd.data_app.add_typer(sharadar_cmd.sharadar_app, name="sharadar")
backtest_cmd.backtest_app.add_typer(portfolio_cmd.portfolio_app)
app.add_typer(deployment_cmd.deployment_app, name="deployment")
app.add_typer(model_cmd.model_app, name="model")
# futures_research_cmd (idea ledger, screen calibration, sources) keeps its `algua futures` paths.
futures_cmd.futures_app.add_typer(futures_research_cmd.research_app)
app.add_typer(futures_cmd.futures_app, name="futures")
app.add_typer(lab_cmd.lab_app, name="lab")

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
