"""Futures research commands: idea ledger, screen calibration, the final exam and outside sources.

Mounted onto ``futures_app`` without a name in ``algua/cli/main.py``, so the commands keep their
``algua futures <command>`` paths.
"""

from pathlib import Path

import typer

from algua.cli._common import ok
from algua.cli.app import emit
from algua.cli.errors import json_errors

research_app = typer.Typer()


def _store():
    from algua.config.settings import get_settings
    from algua.data.store import DataStore

    return DataStore(get_settings().data_dir)


@research_app.command("idea-run")
@json_errors
def idea_run(
    only: list[str] = typer.Option(None, "--only", help="Idea id (repeatable)."),
) -> None:
    """Score new or changed idea files in algua/futures/ideas/ (train/validation; sealed unread).

    Each idea runs at up to nine settings, all counted in the idea ledger.
    """
    from algua.futures.idea_ledger import run

    emit(ok(run(_store(), only)))


@research_app.command("idea-report")
@json_errors
def idea_report() -> None:
    """Apply the current screen to every scored idea, with correlations of daily results."""
    from algua.futures.idea_ledger import report

    emit(ok(report()))


@research_app.command("idea-check")
@json_errors
def idea_check(idea: str) -> None:
    """Run one idea on invented sessions and validate its output (no licensed data, no P&L)."""
    from algua.futures.idea_check import check

    emit(ok(check(idea)))


_SOURCES = Path(__file__).resolve().parents[2] / "deploy" / "futures" / "sources.yaml"


@research_app.command("sources-fetch")
@json_errors
def sources_fetch(
    sources: Path = typer.Option(_SOURCES, "--sources", help="Owner-steered source list."),
) -> None:
    """Queue new arXiv papers for the idea loop (network; videos come from the operator Mac)."""
    from algua.futures import idea_sources as src

    added = src.fetch_arxiv(src.root(), src.load_sources(sources))
    emit(ok({"added": added, **src.status(src.root())}))


@research_app.command("source-add")
@json_errors
def source_add(
    url: str = typer.Option(..., "--url"),
    venue: str = typer.Option(..., "--venue", help="Source key, e.g. youtube/algovibes."),
    bundle: Path = typer.Option(None, "--bundle", help="A Nix watch-skill transcript bundle."),
    text_file: Path = typer.Option(None, "--text-file", help="A text document, e.g. an X digest."),
    doc_id: str = typer.Option("", "--id"),
    title: str = typer.Option("", "--title"),
    kind: str = typer.Option("x", "--kind"),
    folder: Path = typer.Option(None, "--dir", help="Queue folder (the funnel's reading folder)."),
) -> None:
    """Queue one video transcript (--bundle) or text document (--text-file, --id, --title)."""
    from algua.futures import idea_sources as src

    base = folder or src.root()
    if bundle is not None:
        added = src.add_video(base, bundle, url, venue)
    elif text_file is not None and doc_id and title:
        added = src.add(base, kind=kind, venue=venue, doc_id=doc_id, url=url, title=title,
                        published=None, text=text_file.read_text())
    else:
        raise typer.BadParameter("give --bundle, or --text-file with --id and --title")
    emit(ok({"added": added, **src.status(base)}))


@research_app.command("source-take")
@json_errors
def source_take(stamp: str = typer.Option(..., "--stamp", help="Cycle stamp.")) -> None:
    """Driver-facing: move the next queued source to used/ and print it (null when empty)."""
    from algua.futures import idea_sources as src

    emit(ok({"source": src.take(src.root(), stamp)}))


@research_app.command("source-untake")
@json_errors
def source_untake(source_id: str) -> None:
    """Driver-facing: requeue a source whose cycle never ran a model."""
    from algua.futures import idea_sources as src

    src.untake(src.root(), source_id)
    emit(ok({"requeued": source_id}))


@research_app.command("screen-v3-bank")
@json_errors
def screen_v3_bank() -> None:
    """Simulate every outcome the v3 calibration draws from (train/validation; private file)."""
    from algua.futures.continuation_real import LONG_SPLIT, load_sessions
    from algua.futures.idea_ledger import ledger_dir
    from algua.futures.screen_v3_calibration import VERSION, build_bank

    sessions, _ = load_sessions(_store(), LONG_SPLIT)
    bank = build_bank(sessions, LONG_SPLIT)
    path = ledger_dir() / f"{VERSION}.npz"
    bank.save(path)
    emit(ok({"path": str(path), "sessions": len(bank.days), "train": int(bank.train.sum()),
             "fill_rate": round(float(bank.filled.mean()), 4)}))


@research_app.command("screen-v3-calibrate")
@json_errors
def screen_v3_calibrate(
    null_runs: int = typer.Option(2000, "--null-runs", help="Fake ideas per zero-edge cell."),
    power_runs: int = typer.Option(1000, "--power-runs", help="Fake ideas per planted-edge cell."),
) -> None:
    """Screen v3's T* by the preregistered rule, with its false-pass and power tables."""
    from algua.futures.idea_ledger import ledger_dir
    from algua.futures.screen_v3_calibration import VERSION, Bank, calibrate

    emit(ok(calibrate(Bank.load(ledger_dir() / f"{VERSION}.npz"), null_runs, power_runs)))


@research_app.command("prop-replay")
@json_errors
def prop_replay(
    idea: str,
    firm: str = typer.Option(None, "--firm", help="Rulebook name (default: every firm)."),
    partition: str = typer.Option("train", "--partition", help="train or validation."),
) -> None:
    """Replay a one-contract daily P&L under prop-firm rules (ideas scored before screen v3)."""
    from algua.futures import prop_replay as pr
    from algua.futures.idea_ledger import daily

    series = daily(idea).get(partition)
    if not series:
        raise typer.BadParameter(f"no scored {partition} P&L for {idea}")
    usd = [series[d] / 100 for d in sorted(series)]
    books = pr.load()
    names = [firm] if firm else sorted(books)
    emit(ok({"idea": idea, "partition": partition,
             "firms": [{**pr.best_size(books[n], usd), "sizes": None} for n in names]}))


@research_app.command("build-markets")
@json_errors
def build_markets(
    raw_dir: Path = typer.Option(..., "--raw-dir",
                                 help="Root holding markets-raw/<M>/ minute files."),
    through: str = typer.Option("2024-11-26", "--through",
                                help="Exclusive end date (research: the sealed start)."),
) -> None:
    """Build the same-minute cross-market cache (ctx.markets) under the data dir."""
    from datetime import date

    from algua.futures.cross_market import build

    emit(ok({"sessions": build(raw_dir, _store().data_dir, date.fromisoformat(through))}))


def _ledger():
    from algua.futures.idea_ledger import ledger_dir

    return ledger_dir()


@research_app.command("funnel-status")
@json_errors
def funnel_status() -> None:
    """Funnel metrics: 24 h throughput, source yield, screen, candidates and calibration power."""
    from algua.futures.funnel import status

    emit(ok(status(_ledger())))


@research_app.command("watchdog")
@json_errors
def watchdog() -> None:
    """Write loop/health.json, post changes to the ops channel; exit 1 when a red flag is up."""
    from algua.futures.funnel import watchdog as run
    from algua.futures.ops_notify import notify

    health = run(_ledger())
    emit(ok({**health, "notify": notify(_ledger(), health)}))
    if not health["healthy"]:
        raise typer.Exit(1)


@research_app.command("survey-note")
@json_errors
def survey_note(
    folder: Path = typer.Option(..., "--dir", help="The funnel's reading folder."),
    since: str = typer.Option(..., "--since", help="ISO date of the previous survey: items "
                                                   "fetched after that day count."),
    day: str = typer.Option(..., "--day", help="ISO date of this survey (items fetched before "
                                               "its end count)."),
    blocked: int = typer.Option(None, "--blocked", help="Videos YouTube blocked this run."),
) -> None:
    """The dated survey note for algua-kb (ALGUA_FUNNEL_CRITIC answers, every tool off)."""
    from datetime import UTC, datetime, timedelta

    from algua.funnel import survey
    from algua.funnel.ask import asker
    from algua.funnel.jail import models

    start = datetime.fromisoformat(since).replace(tzinfo=UTC) + timedelta(days=1)
    end = datetime.fromisoformat(day).replace(tzinfo=UTC) + timedelta(days=1)
    found = survey.items(folder, start, end)
    ask = asker(models("ALGUA_FUNNEL_CRITIC"), folder.parent / "logs")
    lines = [survey.mechanism(ask, doc) for doc in found]
    queued = len(list((folder / "queue").glob("*.json")))
    emit(ok({"items": len(found), "from": start.date().isoformat(), "to": day,
             "note": survey.note(found, lines, day, start.date().isoformat(), queued=queued,
                                 blocked=blocked)}))
