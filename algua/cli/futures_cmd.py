from datetime import date
from pathlib import Path

import typer

from algua.cli._common import ok
from algua.cli.app import emit
from algua.cli.errors import json_errors
from algua.futures.offline_desk import EntryBlocked
from algua.futures.offline_smoke import Scenario, smoke

futures_app = typer.Typer()


@futures_app.command("synthetic-smoke")
@json_errors
def synthetic_smoke(
    session: str = "2026-03-16",
    worker_image: str | None = None,
    scenario: Scenario = "timed_exit",
    signed_fixture_dir: Path | None = None,
) -> None:
    """Replay the trusted offline MES desk fixture on an H1 fixture session."""
    try:
        result = smoke(
            date.fromisoformat(session),
            worker_image,
            scenario,
            signed_fixture_dir=signed_fixture_dir,
        )
    except EntryBlocked as exc:
        emit(
            {
                "ok": False,
                "mode": "synthetic_offline",
                "code": exc.code,
                "error": str(exc),
                "retryable": False,
                "broker_connection": "pending",
                "broker_qualification": "pending",
                "paper_exit_race_evidence": "pending",
                "live_commissioning": "pending",
                "broker_sends": 0,
                "evidence_admitted": False,
                **({"incident": exc.incident} if exc.incident else {}),
            }
        )
        raise typer.Exit(1) from exc
    emit(ok(result))


@futures_app.command("ibkr-paper")
@json_errors
def ibkr_paper(proposal: Path | None = None, force_close: bool = False) -> None:
    """Read back the paper desk. An explicit proposal submits one attended experiment."""
    from algua.futures.ibkr_paper import run_paper

    try:
        result = run_paper(proposal, force_close)
    except EntryBlocked as exc:
        emit({"ok": False, "code": exc.code, "error": str(exc), "retryable": False})
        raise typer.Exit(1) from exc
    emit(ok(result))


@futures_app.command("synthetic-observe")
@json_errors
def synthetic_observe(session: str = "2026-03-16", save: Path | None = None) -> None:
    """Observe the synthetic desk and optionally save its replay inputs to a new file."""
    from algua.futures.observation_smoke import smoke as observation_smoke

    emit(ok(observation_smoke(date.fromisoformat(session), save)))


@futures_app.command("synthetic-replay")
@json_errors
def synthetic_replay(
    capture: Path,
    save: Path | None = None,
    diagnostic_rescore: bool = typer.Option(
        False, help="Score under current economics explicitly."
    ),
) -> None:
    """Replay a saved synthetic observation, optionally publishing an exact copy."""
    from algua.futures.observation_smoke import replay_capture

    emit(ok(replay_capture(capture, save, diagnostic_rescore=diagnostic_rescore)))


@futures_app.command("synthetic-replay-series")
@json_errors
def synthetic_replay_series(manifest: Path) -> None:
    """Replay an ordered JSON array of {trade_date, capture} fixture windows on one account.

    Capture paths are relative to the manifest. Each declared date needs its own saved capture.
    """
    from algua.futures.observation_series import replay_series

    emit(ok(replay_series(manifest)))


@futures_app.command("synthetic-loop")
@json_errors
def synthetic_loop(session: str = "2026-03-16", worker_image: str | None = None) -> None:
    """Run three synthetic desk episodes with a working bracket across journal restart."""
    import asyncio

    from algua.futures.synthetic_service import synthetic_loop as run

    emit(ok(asyncio.run(run(date.fromisoformat(session), worker_image))))


@futures_app.command("synthetic-rollover")
@json_errors
def synthetic_rollover(
    sessions: str = typer.Option("2026-03-13,2026-03-16", help="Comma-separated trade dates."),
) -> None:
    """Run consecutive fixture sessions on one journal, rolling the contract when flat.

    Trouble (blocked rollover, missing schedule, not flat at close, unexpected block codes) is
    sent through the operator alert hook (ALGUA_ALERT_CMD when set).
    """
    import asyncio

    from algua.config.settings import get_settings
    from algua.futures.session_rollover import synthetic_rollover as run
    from algua.operator.alerts import emit_alert

    alert_cmd = get_settings().alert_cmd

    def alert(kind: str, detail: dict) -> None:
        emit_alert("futures_" + kind, detail, alert_cmd=alert_cmd)

    days = [date.fromisoformat(day.strip()) for day in sessions.split(",") if day.strip()]
    emit(ok(asyncio.run(run(days, alert))))


@futures_app.command("backtest-continuation")
@json_errors
def backtest_continuation() -> None:
    """Backtest the frozen H4 continuation recipe on imported MES history.

    Train (2019-05-06..2023-11-26) and validation (..2024-11-26) only; sealed dates are never read.
    """
    from algua.config.settings import get_settings
    from algua.data.store import DataStore
    from algua.futures.continuation_real import run

    emit(ok(run(DataStore(get_settings().data_dir))))


@futures_app.command("backtest-ideas")
@json_errors
def backtest_ideas() -> None:
    """Backtest three documented intraday MES ideas on train/validation (sealed never read)."""
    from algua.config.settings import get_settings
    from algua.data.store import DataStore
    from algua.futures.continuation_real import SPLIT, load_sessions
    from algua.futures.intraday_ideas import evaluate_ideas

    sessions, skipped = load_sessions(DataStore(get_settings().data_dir))
    result = evaluate_ideas(sessions, SPLIT)
    emit(ok({"sessions_loaded": len(sessions), "sessions_skipped": dict(skipped), **result}))


@futures_app.command("backtest-search")
@json_errors
def backtest_search() -> None:
    """Backtest the round-2 preregistered intraday MES ideas (train/validation; sealed unread)."""
    from algua.config.settings import get_settings
    from algua.data.store import DataStore
    from algua.futures.continuation_real import SPLIT, load_sessions
    from algua.futures.intraday_search import evaluate_search

    sessions, skipped = load_sessions(DataStore(get_settings().data_dir))
    result = evaluate_search(sessions, SPLIT)
    emit(ok({"sessions_loaded": len(sessions), "sessions_skipped": dict(skipped), **result}))


@futures_app.command("backtest-overnight")
@json_errors
def backtest_overnight() -> None:
    """Backtest preregistered multi-day MES holds vs buy-and-hold (train/validation; sealed unread).

    Includes a re-run under the $400 daily flatten and $1,500 drawdown halt.
    """
    from algua.config.settings import get_settings
    from algua.data.store import DataStore
    from algua.futures.overnight_ideas import run

    emit(ok(run(DataStore(get_settings().data_dir))))


@futures_app.command("backtest-gold")
@json_errors
def backtest_gold(
    raw_dir: Path = typer.Option(..., "--raw-dir", help="Private Databento gold CSV folder."),
) -> None:
    """Run the preregistered gold Europe-to-US test (train/validation; sealed unread)."""
    from algua.futures.gold_research import run

    emit(ok(run(raw_dir)))


@futures_app.command("idea-run")
@json_errors
def idea_run(
    only: list[str] = typer.Option(None, "--only", help="Idea id (repeatable)."),
) -> None:
    """Score new or changed idea files in algua/futures/ideas/ (train/validation; sealed unread).

    Every base and ±20% neighbour is counted in the idea ledger.
    """
    from algua.config.settings import get_settings
    from algua.data.store import DataStore
    from algua.futures.idea_ledger import run

    emit(ok(run(DataStore(get_settings().data_dir), only)))


@futures_app.command("idea-report")
@json_errors
def idea_report() -> None:
    """Screen every scored idea at the global trial-count bar, with daily P&L correlations."""
    from algua.futures.idea_ledger import report

    emit(ok(report()))


@futures_app.command("idea-check")
@json_errors
def idea_check(idea: str) -> None:
    """Run one idea on invented sessions and validate its output (no licensed data, no P&L)."""
    from algua.futures.idea_ledger import check

    emit(ok(check(idea)))


_SOURCES = Path(__file__).resolve().parents[2] / "deploy" / "futures" / "sources.yaml"


@futures_app.command("sources-fetch")
@json_errors
def sources_fetch(
    sources: Path = typer.Option(_SOURCES, "--sources", help="Owner-steered source list."),
) -> None:
    """Queue new arXiv papers for the idea loop (network; videos come from the operator Mac)."""
    from algua.futures import idea_sources as src

    added = src.fetch_arxiv(src.root(), src.load_sources(sources))
    emit(ok({"added": added, **src.status(src.root())}))


@futures_app.command("source-add")
@json_errors
def source_add(
    url: str = typer.Option(..., "--url"),
    venue: str = typer.Option(..., "--venue", help="Source key, e.g. youtube/algovibes."),
    bundle: Path = typer.Option(None, "--bundle", help="A Nix watch-skill transcript bundle."),
    text_file: Path = typer.Option(None, "--text-file", help="A text document, e.g. an X digest."),
    doc_id: str = typer.Option("", "--id"),
    title: str = typer.Option("", "--title"),
    kind: str = typer.Option("x", "--kind"),
) -> None:
    """Queue one video transcript (--bundle) or text document (--text-file, --id, --title)."""
    from algua.futures import idea_sources as src

    base = src.root()
    if bundle is not None:
        added = src.add_video(base, bundle, url, venue)
    elif text_file is not None and doc_id and title:
        added = src.add(base, kind=kind, venue=venue, doc_id=doc_id, url=url, title=title,
                        published=None, text=text_file.read_text())
    else:
        raise typer.BadParameter("give --bundle, or --text-file with --id and --title")
    emit(ok({"added": added, **src.status(base)}))


@futures_app.command("source-take")
@json_errors
def source_take(stamp: str = typer.Option(..., "--stamp", help="Cycle stamp.")) -> None:
    """Driver-facing: move the next queued source to used/ and print it (null when empty)."""
    from algua.futures import idea_sources as src

    emit(ok({"source": src.take(src.root(), stamp)}))


@futures_app.command("source-untake")
@json_errors
def source_untake(source_id: str) -> None:
    """Driver-facing: requeue a source whose cycle never ran a model."""
    from algua.futures import idea_sources as src

    src.untake(src.root(), source_id)
    emit(ok({"requeued": source_id}))
