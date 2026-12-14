"""Studies on the shared data layer and scorer, and the check that they reproduce past tests."""

from pathlib import Path

import typer

from algua.cli._common import ok
from algua.cli.app import emit
from algua.cli.errors import json_errors

study_app = typer.Typer(help="Studies on the shared data layer (algua.markets, algua.scoring).")

_RAW = typer.Option(..., "--raw-dir", help="Root holding the owned Databento minute folders.")


def _cache() -> Path:
    from algua.config.settings import get_settings

    return get_settings().data_dir / "markets-cache"


@study_app.command("reproduce")
@json_errors
def reproduce(
    raw_dir: Path = _RAW,
    only: list[str] = typer.Option(None, "--only", help="Study name (repeatable)."),
) -> None:
    """Rerun past tests on the shared layer and list every recorded number that moved."""
    from algua.studies.reproduce import check

    emit(ok(check(raw_dir, _cache(), only)))


@study_app.command("run")
@json_errors
def run(name: str, raw_dir: Path = _RAW) -> None:
    """Run one study (train/validation only; the sealed years are never read)."""
    from algua.studies.reproduce import STUDIES

    if name not in STUDIES:
        raise ValueError(f"unknown study {name!r}; known: {', '.join(STUDIES)}")
    emit(ok(STUDIES[name][0](raw_dir, _cache())))
