"""``algua data``: inspect and verify the immutable data snapshots."""

from __future__ import annotations

import typer

from algua.cli.app import app, emit
from algua.cli.errors import json_errors
from algua.config.settings import get_settings
from algua.data.models import Dataset
from algua.data.store import DataStore

data_app = typer.Typer(help="Immutable data snapshots", no_args_is_help=True)
app.add_typer(data_app, name="data")


def _store() -> DataStore:
    return DataStore(get_settings().data_dir)


@data_app.command("verify")
@json_errors
def verify(
    snapshot_id: str = typer.Option(None, "--snapshot-id", help="verify one snapshot"),
) -> None:
    """Power-loss backstop (#184): read each snapshot's payload back from disk and check it
    against its record. Reports one row per snapshot and exits non-zero if any failed."""
    results = _store().verify_snapshots(snapshot_id)
    failed = sum(1 for r in results if not r["ok"])
    emit(
        {
            "ok": failed == 0,
            "verified": len(results),
            "failed": failed,
            "snapshots": results,
        }
    )
    raise typer.Exit(code=0 if failed == 0 else 1)


@data_app.command("inspect")
@json_errors
def inspect(
    dataset: str = typer.Option(None, "--dataset", help="filter by dataset"),
    snapshot_id: str = typer.Option(None, "--snapshot-id", help="show one snapshot"),
    summary: bool = typer.Option(False, "--summary", help="summarize available datasets"),
) -> None:
    """Inspect recorded point-in-time data snapshots."""
    # Mutually exclusive selectors: reject an ambiguous invocation rather than silently
    # resolving by return-order precedence (which can mask a mistaken query).
    if sum((summary, snapshot_id is not None, dataset is not None)) > 1:
        raise ValueError("pass only one of --summary, --snapshot-id, or --dataset")
    ds = _store()
    if summary:
        emit(ds.summary())
        return
    if snapshot_id is not None:
        emit(ds.get_snapshot(snapshot_id).to_dict())
        return
    emit([rec.to_dict() for rec in ds.list_snapshots(Dataset(dataset) if dataset else None)])
