"""``algua lab``: refresh free data, score hypotheses, report, single-use sealed judge."""

import typer

from algua.cli._common import ok
from algua.cli.app import emit
from algua.cli.errors import json_errors

lab_app = typer.Typer(help="Research lab: broad, cheap, honestly scored hypotheses.")


@lab_app.command("refresh")
@json_errors
def refresh(
    dataset: str = typer.Option(
        "all", help="etf, fred, crypto or all (needs network); futures (owned files only)."),
) -> None:
    """Download the free data lake into ALGUA_LAB_DIR."""
    from algua.lab import data

    steps = {"fred": data.refresh_fred, "etf": data.refresh_etf, "crypto": data.refresh_crypto}
    if dataset == "futures":
        steps = {"futures": data.refresh_futures}
    emit(ok({k: f() for k, f in steps.items() if dataset in (k, "all")}))


@lab_app.command("run")
@json_errors
def run(
    only: list[str] = typer.Option(None, "--only", help="Hypothesis id (repeatable)."),
    workers: int = typer.Option(4, help="Parallel processes."),
    force: bool = typer.Option(False, help="Rescore unchanged variants (counted again)."),
) -> None:
    """Score every new or changed hypothesis on train/validation (sealed never read)."""
    from algua.lab.runner import run_campaign

    emit(ok(run_campaign(only, workers, force)))


@lab_app.command("report")
@json_errors
def report(top: int = typer.Option(30, help="Rows in the leaderboard.")) -> None:
    """Leaderboard, survivors, families and the global trial count."""
    from algua.lab.runner import report as build

    emit(ok(build(top)))


@lab_app.command("judge")
@json_errors
def judge(hypothesis: str) -> None:
    """Spend the sealed window once for an unchanged survivor (pass/fail/inconclusive only)."""
    from algua.lab.runner import judge as screen

    emit(ok(screen(hypothesis)))
