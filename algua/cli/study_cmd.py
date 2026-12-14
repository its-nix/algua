"""The check that past tests reproduce on the shared data layer and scorer.

Only reproductions of already-ledgered tests run here. A new study gets a command once the single
trial ledger exists, so every new result is counted (AGENTS.md rule 4).
"""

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

