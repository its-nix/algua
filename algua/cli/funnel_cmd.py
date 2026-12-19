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
    from algua.funnel.work import Work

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
    for_judge: bool = typer.Option(False, help="Judge user only: through the last owned day."),
) -> None:
    """Write the minute panel of every funnel market (ALGUA_FUNNEL_PANEL) from the owned files."""
    from algua.funnel import exam, forward, panel

    if for_judge:
        if not os.environ.get("ALGUA_FUNNEL_PANEL"):
            raise ValueError("set ALGUA_FUNNEL_PANEL to the judge's own folder")
        about = panel.build(raw_dir, _panel(), forward.OWNED, exam.FIRST, judge=True)
    else:
        about = panel.build(raw_dir, _panel())
    emit(ok(about))


def _work_home() -> Path:
    return Path(os.environ.get("ALGUA_FUNNEL_WORK")
                or Path.home() / "algua-data" / "funnel" / "work").resolve()  # the jail binds it


def _found_links(home: Path) -> list[str]:
    path = home / "links.json"
    return [x["text"] for x in json.loads(path.read_text())["links"]] if path.exists() else []


def _next_reading(home: Path) -> str | None:
    """The next unread paper; fetched from arXiv when none is waiting. None when that fails."""
    from algua.futures import idea_sources

    base = home / "reading"
    doc = idea_sources.take(base, "funnel")
    if doc is None:
        try:
            idea_sources.fetch_arxiv(base, idea_sources.load_sources(
                Path(__file__).resolve().parents[2] / "deploy" / "futures" / "sources.yaml"))
        except Exception as exc:  # noqa: BLE001 - reading is optional: another theme goes on
            typer.echo(f"no reading: {type(exc).__name__}", err=True)
        doc = idea_sources.take(base, "funnel")
    return None if doc is None else f"{doc['title']}\n{doc['url']}\n\n{doc['text']}"


def _batch(home: Path, writer: list[str], critic: list[str]) -> "Work":
    from algua.funnel.ask import asker
    from algua.funnel.drive import DriveClient
    from algua.funnel.facts import facts
    from algua.funnel.jail import JailedFunnel
    from algua.funnel.ledger import ledger_path
    from algua.funnel.panel import Panel
    from algua.funnel.score import Scorer
    from algua.funnel.sheet import Sheet
    from algua.funnel.themes import Themes
    from algua.funnel.work import Work
    from algua.primitives.atomic_io import write_text_atomic

    known, tried = home / "facts.json", home / "tried.txt"
    if not known.exists():
        write_text_atomic(json.dumps(facts(Scorer(Panel.load(_panel())))), known)
    ledger_path().parent.mkdir(parents=True, exist_ok=True)  # the jail binds it
    return Work(home, asker(writer, home / "logs"), asker(critic, home / "logs"),
                JailedFunnel(_panel(), ledger_path()), Sheet(DriveClient.from_env()),
                json.loads(known.read_text()), tried.read_text().split() if tried.exists() else (),
                Themes(_found_links(home), lambda: _next_reading(home)),
                lambda line: typer.echo(line, err=True))


@funnel_app.command("work")
@json_errors
def work(cards: int = typer.Option(..., help="Stop when this many ideas in all have a card.")
         ) -> None:
    """Steps 1 to 6 for a batch of ideas, with the Ideas sheet (server only).

    Needs ALGUA_FUNNEL_WRITER and ALGUA_FUNNEL_CRITIC (models, first that answers) and the Drive
    settings. The work folder may hold ``tried.txt``, names of older ideas, one per line, and
    ``links.json`` from ``funnel links``.
    """
    from algua.funnel.ask import NoModel
    from algua.funnel.jail import models
    from algua.primitives.flock import file_lock

    writer, critic = models("ALGUA_FUNNEL_WRITER"), models("ALGUA_FUNNEL_CRITIC")
    if set(writer) & set(critic):
        raise ValueError("the writer and the critic must be different models")
    home = _work_home()
    with file_lock(home / "lock", blocking=False):  # before all else: the timer's run, or by hand
        try:
            emit(ok(_batch(home, writer, critic).run(cards)))
        except NoModel as exc:  # a usage limit: the next run goes on from here
            emit(ok({"waiting": str(exc)}))


@funnel_app.command("reopen")
@json_errors
def reopen() -> None:
    """Let ``work`` test the ideas that stopped on the writer's guess of their size (server only;
    preregistered 2026-12-17)."""
    from algua.funnel.progress import reopen as send_on
    from algua.primitives.flock import file_lock

    home = _work_home()
    with file_lock(home / "lock", blocking=False):
        ids = send_on(home)
    emit(ok({"reopened": len(ids), "ideas": ids}))


@funnel_app.command("check")
@json_errors
def check(file: Path) -> None:
    """Run an idea file on invented prices: no data, no trial, nothing frozen. Like ``test`` and the
    steps after it, this runs the file's code: ``work`` does so in a jail, by hand read it first."""
    from algua.funnel.flow import check as on_invented

    got = on_invented(file.stem, file.read_text())
    emit(got)
    if not got["ok"]:
        raise typer.Exit(code=1)


@funnel_app.command("test")
@json_errors
def first_test(
    file: Path = typer.Argument(..., help="The idea; its file name is its name."),
    link: bool = typer.Option(False, help="The idea came from the link search."),
    theme: str = typer.Option("owner", "--from", help="Its theme: reading and owner are tagged."),
) -> None:
    """Step 4: freeze the idea's code and where it came from, and test it on 2010 to 2018."""
    emit(ok(_flow().test(file.stem, file.read_text(), link, theme)))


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


@funnel_app.command("eda")
@json_errors
def eda(
    idea: str | None = typer.Argument(None, help="An idea in the funnel's ledger."),
    batch: bool = typer.Option(False, "--batch", help="Every idea, and a page across them."),
    out: Path | None = typer.Option(None, help="Default: $ALGUA_DATA_DIR/funnel/eda."),
    start: str | None = typer.Option(None, help="First day; default the training start."),
    end: str | None = typer.Option(None, help="Day after the last; at most the validation start."),
    here: bool = typer.Option(False, "--here", help="Run idea code in this process, not a jail."),
) -> None:
    """Exploratory pages of an idea's trades on the training years (server: licensed data)."""
    from algua.funnel import eda_run

    emit(ok(eda_run.command(idea, batch, out, (start, end), here, _panel())))


@funnel_app.command("fakes")
@json_errors
def fakes(
    out: Path = typer.Option(..., help="One line per fake idea; a rerun goes on where it stopped."),
    ideas: int = typer.Option(1000, help="Worthless ideas in each of the six cells."),
    power: int = typer.Option(200, help="Ideas with a real edge in each power cell."),
    jobs: int = typer.Option(4, help="Processes."),
    entry: str = typer.Option("limit", help="The fake ideas' entry: limit, market or stop."),
    rounds: int = typer.Option(3, help="Refinement rounds, each screened (0 to 3)."),
) -> None:
    """How often worthless ideas pass the funnel (preregistered 2026-12-16; entries 2026-12-18)."""
    from algua.funnel import fakes as f

    if entry not in f.ENTRIES or not 0 <= rounds <= f.ROUNDS:
        raise ValueError(f"entry is one of {list(f.ENTRIES)}; rounds 0 to {f.ROUNDS}")
    rows = f.run_all(_panel(), out, f.cells(ideas, power, entry), jobs, work=f.worker(rounds))
    emit(ok({"cells": f.table(rows)}))


@funnel_app.command("exam-bar")
@json_errors
def exam_bar(out: Path = typer.Option(..., help="One line per idea; a rerun goes on there."),
             jobs: int = typer.Option(2), screened_in: Path | None = typer.Option(None)) -> None:
    """The sealed-only exam's bar, from fake ideas at zero fixes (preregistered 2026-12-18)."""
    from algua.funnel import exam_bar as e

    emit(ok(e.main(_panel(), out, jobs, screened_in)))


@funnel_app.command("links")
@json_errors
def links(out: Path = typer.Option(..., help="Where the found links go, for ``work``.")) -> None:
    """Search 2010 to 2018 for unexpected links, next to what luck gives (preregistered)."""
    from algua.funnel import links as search
    from algua.funnel.fakes import SEED
    from algua.funnel.panel import Panel
    from algua.funnel.score import Scorer
    from algua.funnel.scrambled import SCRAMBLES

    got = search.search(search.measure(Scorer(Panel.load(_panel()))), SCRAMBLES, SEED)
    out.write_text(json.dumps(got, indent=1))
    emit(ok({k: v for k, v in got.items() if k != "links"}))


@funnel_app.command("fake-links")
@json_errors
def fake_links(
    out: Path = typer.Option(..., help="One line per idea; a rerun goes on where it stopped."),
    rounds: int | None = typer.Option(None, help="Fixes allowed; default: as many as now."),
    jobs: int = typer.Option(4, help="Processes."),
) -> None:
    """Links of scrambled data through the funnel: sets the 2019 to 2023 bar (preregistered)."""
    from algua.funnel import scrambled
    from algua.funnel.flow import MAX_FIXES

    rows = scrambled.run_links(_panel(), out, scrambled.link_draws(), jobs)
    emit(ok(scrambled.link_bar(rows, MAX_FIXES if rounds is None else rounds)))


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
