import asyncio
import json
from dataclasses import replace
from datetime import date, timedelta

from typer.testing import CliRunner

from algua.cli.futures_cmd import futures_app
from algua.futures import synthetic_service as service
from algua.futures.market import fixture_schedule
from algua.futures.offline_desk import ACCOUNT, EntryBlocked, Observation
from algua.futures.offline_smoke import fixture_bar, fixture_replies
from algua.futures.synthetic_service import ClosedMinute, FakeGateway, serve

SESSION = fixture_schedule().on(date(2025, 1, 9))  # early close
BAR = fixture_bar(SESSION, SESSION.entry_cutoff - timedelta(minutes=4))
NOW = int(BAR.end.timestamp())


def gateway():
    return FakeGateway(Observation(service.Snapshot(ACCOUNT, True, {}, (), (), ()), NOW, 24000))


def test_installed_command_reopens_busy_and_runs_two_more_episodes():
    result = CliRunner().invoke(futures_app, ["synthetic-loop", "--session", "2025-01-09"])
    assert result.exit_code == 0, result.output
    body = json.loads(result.output)
    assert body["staged_episodes"] == 3
    assert body["priority_skips"] == {"secondary": 3}
    assert body["decisions"] == {"replayed_bar": 1, "exposure": 1}
    assert body["quiescent_before_restart"] is False and body["quiescent"] is True
    assert body["broker_sends"] == 0 and body["evidence_admitted"] is False


def test_periodic_readback_hits_deadline_while_feed_is_silent(tmp_path, monkeypatch):
    fake = gateway()
    now = NOW
    deadline_seen = asyncio.Event()
    original = service.observe

    def observe(*args, **kwargs):
        try:
            return original(*args, **kwargs)
        except EntryBlocked as exc:
            if exc.code == "flat_deadline":
                deadline_seen.set()
            raise

    monkeypatch.setattr(service, "observe", observe)

    async def feed():
        nonlocal now
        event = ClosedMinute(BAR)
        yield event
        await event.handled.wait()
        now = int(SESSION.flat_check.timestamp())
        # Fresh quote at the Gateway, with no bar or pushed account callback.
        fake.observation = replace(fake.observation, at=now)
        await asyncio.wait_for(deadline_seen.wait(), timeout=2)

    result = asyncio.run(
        serve(
            tmp_path / "desk",
            SESSION,
            fake,
            feed(),
            lambda: now,
            lambda bar: fixture_replies(bar, tmp_path, None),
            poll_seconds=0.01,
        )
    )
    assert result.staged == 1 and not result.quiescent
    assert result.observations["flat_deadline"] >= 1


def test_stalled_worker_does_not_block_events_or_timer(tmp_path, monkeypatch):
    fake = gateway()
    now = NOW - 1
    started = asyncio.Event()
    release = asyncio.Event()
    polled = asyncio.Event()
    observed = []
    original = service.observe

    def observe(journal, session, event, at, **kwargs):
        if started.is_set() and not release.is_set():
            observed.append((event.snapshot.complete, at))
            if at > NOW:
                polled.set()
        return original(journal, session, event, at, **kwargs)

    monkeypatch.setattr(service, "observe", observe)

    async def collect(bar):
        assert not started.is_set()
        started.set()
        await release.wait()
        return await fixture_replies(bar, tmp_path, None)

    async def feed():
        nonlocal now
        yield ClosedMinute(BAR)  # still open; must not consume its cursor
        now = NOW
        pending = ClosedMinute(BAR)
        yield pending
        await asyncio.wait_for(started.wait(), timeout=2)
        yield ClosedMinute(BAR)  # same minute while the first worker is still pending
        yield replace(fake.observation, snapshot=replace(fake.observation.snapshot, complete=False))
        assert (False, NOW) in observed
        now += 60
        await asyncio.wait_for(polled.wait(), timeout=2)
        release.set()
        await pending.handled.wait()

    result = asyncio.run(
        serve(tmp_path / "desk", SESSION, fake, feed(), lambda: now, collect, poll_seconds=0.01)
    )
    assert result.staged == 0
    assert result.decisions == {"stale_bar": 2, "replayed_bar": 1}
    assert result.observations["unreconciled"] >= 2


def test_missing_gateway_echo_on_restart_blocks_fresh_entry(tmp_path):
    path = tmp_path / "desk"
    fake = gateway()
    empty = fake.observation

    async def opening():
        event = ClosedMinute(BAR)
        yield event
        await event.handled.wait()

    async def collect(bar):
        return await fixture_replies(bar, tmp_path, None)

    result = asyncio.run(serve(path, SESSION, fake, opening(), lambda: NOW, collect))
    assert result.staged == 1 and len(fake.observation.snapshot.orders) == 4
    later = fixture_bar(SESSION, BAR.end)

    async def restarted():
        yield ClosedMinute(BAR)
        yield ClosedMinute(later)

    fake.observation = replace(empty, at=NOW + 60)
    result = asyncio.run(serve(path, SESSION, fake, restarted(), lambda: NOW + 60, collect))
    assert result.staged == 0 and result.quiescent is False
    assert result.decisions == {"replayed_bar": 1, "unreconciled": 1}
    assert result.observations["unreconciled"] >= 1


def test_shutdown_cancels_pending_worker_and_restart_keeps_reservation(tmp_path):
    path = tmp_path / "desk"
    fake = gateway()
    started = asyncio.Event()
    stopped = asyncio.Event()

    async def interrupted():
        yield ClosedMinute(BAR)
        await asyncio.wait_for(started.wait(), timeout=2)

    async def collect(bar):
        started.set()
        try:
            await asyncio.Future()
        finally:
            stopped.set()

    result = asyncio.run(serve(path, SESSION, fake, interrupted(), lambda: NOW, collect))
    assert stopped.is_set() and result.staged == 0

    async def replay():
        yield ClosedMinute(BAR)

    async def unexpected_collection(bar):
        raise AssertionError("replayed a consumed decision")

    result = asyncio.run(serve(path, SESSION, fake, replay(), lambda: NOW, unexpected_collection))
    assert result.decisions == {"replayed_bar": 1} and result.staged == 0
