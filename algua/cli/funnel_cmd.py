"""The one funnel (spec 2026-12-15-one-funnel-design): its data panel and the blind exam."""

import json
import os
from pathlib import Path

import typer

from algua.cli._common import ok
from algua.cli.app import emit
from algua.cli.errors import json_errors

funnel_app = typer.Typer(help="The one funnel: idea, test, refine, screen, exam (algua.funnel).")


def _panel() -> Path:
    return Path(os.environ.get("ALGUA_FUNNEL_PANEL")
                or Path.home() / "algua-data" / "funnel" / "research-panel")


def _judge_paths() -> tuple[Path, Path]:
    inbox = Path(os.environ.get("ALGUA_JUDGE_INBOX")
                 or Path.home() / "algua-data" / "futures-ideas" / "holdout-inbox")
    return inbox, Path(os.environ.get("ALGUA_JUDGE_STATE", "/var/lib/algua-judge/state"))


@funnel_app.command("build-panel")
@json_errors
def build_panel(
    raw_dir: Path = typer.Option(..., "--raw-dir", help="Root of the owned Databento folders."),
    for_judge: bool = typer.Option(False, help="Judge user only: the sealed years' panel."),
) -> None:
    """Write the eight-market minute panel (ALGUA_FUNNEL_PANEL) from the owned price files."""
    from algua.funnel import exam, panel

    if for_judge:
        if not os.environ.get("ALGUA_FUNNEL_PANEL"):
            raise ValueError("set ALGUA_FUNNEL_PANEL to the judge's own folder")
        about = panel.build(raw_dir, _panel(), exam.END, exam.FIRST, judge=True)
    else:
        about = panel.build(raw_dir, _panel())
    emit(ok(about))


@funnel_app.command("fakes")
@json_errors
def fakes(
    out: Path = typer.Option(..., help="One line per fake idea; a rerun goes on where it stopped."),
    ideas: int = typer.Option(1000, help="Worthless ideas in each of the six cells."),
    power: int = typer.Option(200, help="Ideas with a real edge in each power cell."),
    jobs: int = typer.Option(4, help="Processes."),
) -> None:
    """How often worthless ideas pass the funnel (preregistered 2026-12-16)."""
    from algua.funnel import fakes as f

    emit(ok({"cells": f.table(f.run_all(_panel(), out, f.cells(ideas, power), jobs))}))


@funnel_app.command("judge")
@json_errors
def judge() -> None:
    """Judge user only: examine unjudged submissions on the sealed years; prints counts only."""
    from algua.funnel import exam

    emit(ok(exam.judge(_panel(), *_judge_paths())))


@funnel_app.command("exam-summary")
@json_errors
def exam_summary() -> None:
    """Aggregate exam counts (the leak monitor); never per-idea results or numbers."""
    emit(ok(json.loads((_judge_paths()[1] / "summary.json").read_text())))
