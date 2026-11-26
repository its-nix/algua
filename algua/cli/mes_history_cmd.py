import os
from pathlib import Path

import typer

from algua.cli._common import ok
from algua.cli.app import emit
from algua.cli.errors import json_errors
from algua.config.settings import get_settings
from algua.data.mes_history import import_mes_history
from algua.data.store import DataStore
from algua.futures.history_crosswalk import intake_crosswalk
from algua.futures.history_quote import quote_sessions

history_app = typer.Typer()


@history_app.command("import-mes-history")
@json_errors
def import_history(
    file: Path = typer.Option(..., "--file", help="Local Databento OHLCV-1m CSV"),
    contract_month: str = typer.Option(..., "--contract-month", help="Delivery month YYYY-MM"),
    as_of: str = typer.Option(..., "--as-of", help="Timestamp of source availability with offset"),
) -> None:
    """Snapshot an offline dated MES contract and its original input."""
    snapshot = import_mes_history(DataStore(get_settings().data_dir), file, contract_month, as_of)
    emit(ok({"snapshot": snapshot.to_dict()}))


@history_app.command("quote-mes-history")
@json_errors
def quote_history(
    sessions: Path = typer.Option(..., "--sessions", help="Private dated exchange-session CSV"),
) -> None:
    """Estimate GLBX.MDP3 minute history using only historical metadata."""
    emit(ok(quote_sessions(sessions, os.environ.get("DATABENTO_API_KEY", ""))))


@history_app.command("intake-mes-crosswalk")
@json_errors
def crosswalk(
    front: Path = typer.Option(..., "--front"),
    raw: Path = typer.Option(..., "--raw"),
    sessions: Path = typer.Option(..., "--sessions"),
    output: Path = typer.Option(..., "--output"),
) -> None:
    """Validate saved symbology responses against the dated MES session ledger."""
    emit(ok(intake_crosswalk(front, raw, sessions, output)))
