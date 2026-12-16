"""The one funnel (spec 2026-12-15-one-funnel-design): its data panel and the blind exam."""

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING

import typer

from algua.cli._common import ok
from algua.cli.app import emit
from algua.cli.errors import json_errors

if TYPE_CHECKING:
    from algua.funnel.flow import Flow

funnel_app = typer.Typer(help="The one funnel: idea, test, refine, screen, exam (algua.funnel).")


def _panel() -> Path:
    return Path(os.environ.get("ALGUA_FUNNEL_PANEL")
                or Path.home() / "algua-data" / "funnel" / "research-panel")


def _flow() -> "Flow":
    from algua.funnel.flow import Flow
    from algua.funnel.ledger import Ledger, ledger_path
    from algua.funnel.panel import Panel
    from algua.funnel.score import Scorer

    return Flow(Scorer(Panel.load(_panel())), Ledger(ledger_path()))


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


@funnel_app.command("work")
@json_errors
def work(cards: int = typer.Option(..., help="Stop when this many ideas in all have a card.")
         ) -> None:
    """Steps 1 to 6 for a batch of ideas, with the Ideas sheet (server only).

    Needs ALGUA_FUNNEL_WRITER and ALGUA_FUNNEL_CRITIC (models, first that answers) and the Drive
    settings. ``tried.txt`` in the work folder may hold names of older ideas, one per line.
    """
    from algua.funnel.ask import asker
    from algua.funnel.drive import DriveClient
    from algua.funnel.facts import facts
    from algua.funnel.jail import JailedFunnel, models
    from algua.funnel.ledger import ledger_path
    from algua.funnel.panel import Panel
    from algua.funnel.score import Scorer
    from algua.funnel.sheet import Sheet
    from algua.funnel.work import Work

    writer, critic = models("ALGUA_FUNNEL_WRITER"), models("ALGUA_FUNNEL_CRITIC")
    if set(writer) & set(critic):
        raise ValueError("the writer and the critic must be different models")
    home = Path(os.environ.get("ALGUA_FUNNEL_WORK")
                or Path.home() / "algua-data" / "funnel" / "work")
    home.mkdir(parents=True, exist_ok=True)
    known, tried = home / "facts.json", home / "tried.txt"
    if not known.exists():
        known.write_text(json.dumps(facts(Scorer(Panel.load(_panel())))))
    got = Work(home, asker(writer, home / "logs"), asker(critic, home / "logs"),
               JailedFunnel(_panel(), ledger_path(), home), Sheet(DriveClient.from_env()),
               json.loads(known.read_text()), tried.read_text().split() if tried.exists() else (),
               lambda line: typer.echo(line, err=True)).run(cards)
    emit(ok(got))


@funnel_app.command("check")
@json_errors
def check(file: Path) -> None:
    """Run an idea file on invented prices: no data, no trial, nothing frozen."""
    from algua.funnel.flow import check as on_invented

    got = on_invented(file.stem, file.read_text())
    emit(got)
    if not got["ok"]:
        raise typer.Exit(code=1)


@funnel_app.command("test")
@json_errors
def first_test(file: Path = typer.Argument(..., help="The idea; its file name is its name.")
               ) -> None:
    """Step 4: freeze the idea's code and test it on 2010 to 2018, before costs."""
    emit(ok(_flow().test(file.stem, file.read_text())))


@funnel_app.command("losses")
@json_errors
def losses(idea: str) -> None:
    """Step 5: where a tested idea wins and loses in the early years, and the fixes left to try."""
    emit(ok(_flow().losses(idea)))


@funnel_app.command("fix")
@json_errors
def fix(idea: str, name: str = typer.Argument(..., help="A fix from the menu of `losses`.")
        ) -> None:
    """Step 5: try one fix. It stays only if it helps in the early and in the late years."""
    emit(ok(_flow().fix(idea, name)))


@funnel_app.command("screen")
@json_errors
def screen(idea: str) -> None:
    """Step 6, once: all training years after costs. Ends refinement."""
    emit(ok(_flow().screen(idea)))


@funnel_app.command("submit")
@json_errors
def submit(idea: str) -> None:
    """Step 7: queue a screened idea for the judge, with its evidence from the ledger."""
    emit(ok(_flow().submit(idea, _judge_paths()[0])))


@funnel_app.command("report")
@json_errors
def report() -> None:
    """How far every idea came."""
    from algua.funnel.flow import report as summary
    from algua.funnel.ledger import Ledger, ledger_path

    emit(ok(summary(Ledger(ledger_path()))))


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
