import asyncio
import json
from dataclasses import replace
from datetime import date, timedelta

from typer.testing import CliRunner

from algua.cli.futures_cmd import futures_app
from algua.futures.journal import Leg, Order, Snapshot
from algua.futures.market import fixture_schedule
from algua.futures.offline_desk import ACCOUNT, Observation
from algua.futures.offline_smoke import fixture_bar, fixture_replies
from algua.futures.session_rollover import serve_sessions, synthetic_rollover
from algua.futures.synthetic_service import ClosedMinute, FakeGateway

MARCH13, MARCH16 = date(2026, 3, 13), date(2026, 3, 16)


def test_rolls_from_march_to_june_contract_when_flat():
    alerts = []
    body = asyncio.run(synthetic_rollover([MARCH13, MARCH16], lambda k, d: alerts.append(k)))
    assert body["stopped"] is None and alerts == []
    assert [s["contract"] for s in body["sessions"]] == ["MESH2026", "MESM2026"]
    assert all(s["staged"] == 1 and s["quiescent"] for s in body["sessions"])


def test_missing_schedule_date_stops_and_alerts():
    alerts = []
    body = asyncio.run(
        synthetic_rollover([MARCH13, date(2026, 3, 14)], lambda k, d: alerts.append(k))
    )
    assert body["stopped"] == "missing_schedule" and alerts == ["missing_schedule"]
    assert len(body["sessions"]) == 1


def _run(tmp_path, days, gateway, events):
    alerts = []

    async def proposals(bar):
        return await fixture_replies(bar, tmp_path, None)

    result = asyncio.run(
        serve_sessions(
            tmp_path / "journal.sqlite", fixture_schedule(), days, gateway, events,
            lambda: int(gateway.observation.at), proposals,
            alert=lambda kind, detail: alerts.append(kind),
        )
    )
    return result, alerts


def test_working_bracket_at_close_stops_before_next_session(tmp_path):
    session = fixture_schedule().on(MARCH13)
    bar = fixture_bar(session, session.entry_cutoff - timedelta(minutes=5))
    gateway = FakeGateway(
        Observation(Snapshot(ACCOUNT, True, {}, (), (), ()), int(bar.end.timestamp()), 24000)
    )

    async def events(_session):
        event = ClosedMinute(bar)
        yield event
        await event.handled.wait()  # bracket stays working through the close

    result, alerts = _run(tmp_path, [MARCH13, MARCH16], gateway, events)
    assert result.stopped == "not_flat_at_close"
    assert [s["trade_date"] for s in result.sessions] == ["2026-03-13"]
    assert alerts[-1] == "not_flat_at_close"


def test_contract_change_refused_with_working_order(tmp_path):
    leg = Leg("e1/P", "e1", 202603, "P", 1, None, None, 24000, None, None)
    snapshot = Snapshot(ACCOUNT, True, {}, (Order(leg, "working", "x"),), (), ())
    session = fixture_schedule().on(MARCH16)
    gateway = FakeGateway(Observation(snapshot, int(session.opens_at.timestamp()), 24000))

    async def events(_session):
        yield replace(gateway.observation)

    result, alerts = _run(tmp_path, [MARCH16], gateway, events)
    assert result.stopped == "rollover_blocked" and alerts == ["rollover_blocked"]
    assert result.sessions == []


def test_cli_runs_rollover():
    result = CliRunner().invoke(futures_app, ["synthetic-rollover"])
    assert result.exit_code == 0, result.output
    body = json.loads(result.output)
    assert body["broker_sends"] == 0 and body["stopped"] is None


def _working(contract: int):
    leg = Leg("e1/P", "e1", contract, "P", 1, None, None, 24000, None, None)
    return Snapshot(ACCOUNT, True, {}, (Order(leg, "working", "x"),), (), ())


def test_restart_mid_session_resumes_on_same_contract(tmp_path):
    session = fixture_schedule().on(MARCH16)  # MESM2026
    gateway = FakeGateway(Observation(_working(202606), int(session.opens_at.timestamp()), 24000))

    async def events(_session):
        yield replace(gateway.observation)

    result, alerts = _run(tmp_path, [MARCH16], gateway, events)
    assert "rollover_blocked" not in alerts
    assert [s["trade_date"] for s in result.sessions] == ["2026-03-16"]


def test_restart_with_old_contract_exposure_blocks_roll(tmp_path):
    session = fixture_schedule().on(MARCH16)  # MESM2026; exposure left on MESH2026
    gateway = FakeGateway(Observation(_working(202603), int(session.opens_at.timestamp()), 24000))

    async def events(_session):
        yield replace(gateway.observation)

    result, alerts = _run(tmp_path, [MARCH16], gateway, events)
    assert result.stopped == "rollover_blocked" and result.sessions == []


def test_service_crash_alerts_then_raises(tmp_path):
    import sqlite3

    import pytest

    session = fixture_schedule().on(MARCH13)
    empty = Snapshot(ACCOUNT, True, {}, (), (), ())
    gateway = FakeGateway(Observation(empty, int(session.opens_at.timestamp()), 24000))
    (tmp_path / "journal.sqlite").mkdir()  # journal path unusable: database cannot open

    async def events(_session):
        yield replace(gateway.observation)

    alerts = []

    async def proposals(bar):
        return await fixture_replies(bar, tmp_path, None)

    with pytest.raises((OSError, sqlite3.Error)):
        asyncio.run(
            serve_sessions(
                tmp_path / "journal.sqlite", fixture_schedule(), [MARCH13], gateway, events,
                lambda: int(gateway.observation.at), proposals,
                alert=lambda kind, detail: alerts.append(kind),
            )
        )
    assert alerts == ["service_error"]
