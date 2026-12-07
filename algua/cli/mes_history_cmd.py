import os
from pathlib import Path

import typer

from algua.cli._common import ok
from algua.cli.app import emit
from algua.cli.errors import json_errors
from algua.config.settings import get_settings
from algua.data.es_proxy_history import import_es_proxy
from algua.data.mes_history import import_mes_history
from algua.data.store import DataStore
from algua.futures.history_crosswalk import intake_crosswalk, prepare_quote_manifest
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


@history_app.command("import-es-proxy")
@json_errors
def import_es(
    raw_dir: Path = typer.Option(..., "--raw-dir", help="Folder of ES.v.0 OHLCV-1m CSV exports"),
    as_of: str = typer.Option(..., "--as-of", help="Timestamp of source availability with offset"),
) -> None:
    """Snapshot pre-2019 ES minutes as research-only MES history (one snapshot per contract)."""
    records = import_es_proxy(DataStore(get_settings().data_dir), raw_dir, as_of)
    emit(ok({
        "snapshots": [r.snapshot_id for r in records],
        "contracts": [r.symbols[0] for r in records],
    }))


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


@history_app.command("prepare-mes-quote-manifest")
@json_errors
def prepare_manifest(
    crosswalk: Path = typer.Option(..., "--crosswalk"),
    crosswalk_sha256: str = typer.Option(..., "--crosswalk-sha256"),
    sessions: Path = typer.Option(..., "--sessions"),
    output: Path = typer.Option(..., "--output"),
) -> None:
    """Prepare a private quote CSV offline from a verified crosswalk and its ledger."""
    emit(ok(prepare_quote_manifest(crosswalk, crosswalk_sha256, sessions, output)))
