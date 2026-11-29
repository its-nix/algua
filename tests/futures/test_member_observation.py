import asyncio
import json
import subprocess
from datetime import date, timedelta

from algua.futures import desk_replay, member_observation, observation_smoke, simulator
from algua.futures.journal import paper_journal
from algua.futures.market import MarketSession, fixture_schedule
from algua.futures.offline_desk import ACCOUNT, MEMBERS, context
from algua.futures.offline_smoke import fixture_bar
from algua.futures.proposal import validate

DAY = date(2026, 3, 16)
MINUTE = timedelta(minutes=1)


def test_capture_and_replay_working_orders_with_actual_fixture_workers(tmp_path, monkeypatch):
    # Make a busy batch wait until the executor has rejected that minute.
    # This would deadlock if busy observation held up the entry or account path.
    release = asyncio.Event()
    collect = observation_smoke.capture
    cutoff = fixture_schedule().on(DAY).entry_cutoff

    async def delayed(bar, clock, *, members):
        if bar.end == cutoff - 2 * MINUTE:
            await asyncio.wait_for(release.wait(), timeout=5)
        return await collect(bar, clock, members=members)

    decide = observation_smoke.decide

    async def tracked_decide(journal, bar, *args, **kwargs):
        try:
            return await decide(journal, bar, *args, **kwargs)
        finally:
            if bar.end == cutoff - 2 * MINUTE:
                release.set()

    monkeypatch.setattr(observation_smoke, "capture", delayed)
    monkeypatch.setattr(observation_smoke, "decide", tracked_decide)
    with paper_journal(tmp_path / "journal", ACCOUNT) as journal:
        batches, execution = asyncio.run(observation_smoke.observe_session(DAY, journal))
    assert execution[:3] == ["staged", "exposure", "exposure"]
    assert execution[3:] == ["entry_cutoff"] * 6
    for batch in batches:
        assert tuple(m.member for m in batch.members) == tuple(m for m, _ in MEMBERS)
        for reply, (member, cap) in zip(batch.members, MEMBERS, strict=True):
            request = json.loads(reply.request)
            expected = context(member, cap, batch.bar)
            assert request == {
                "member": member,
                "episode": expected.episode,
                "contract": expected.contract,
                "close_ticks": 24000,
            }
            assert reply.stdout.endswith(b"\n")  # exact worker stdout, including print newline
            proposal = validate(reply.stdout, expected)
            assert proposal.side == ("long" if member == "primary" else "short")
            assert batch.bar.end <= reply.available_at <= batch.available_at

    frames = tuple(b.frame() for b in batches)
    original = desk_replay.replay(frames)
    assert [a.outcome for a in original.attempts[:3]] == ["expired", "exposure", "exposure"]
    simulate = simulator.simulate

    def one_minute_expiry(member, proposal, bar, following):
        # Run the same H3 minute/fill loop with an actual one-minute order lifetime.
        with monkeypatch.context() as model:
            model.setattr(MarketSession, "entry_expiry", property(lambda _: bar.end + MINUTE))
            return simulate(member, proposal, bar, following)

    monkeypatch.setattr(simulator, "VERSION", "synthetic-one-minute-expiry")
    monkeypatch.setattr(simulator, "simulate", one_minute_expiry)
    revised = desk_replay.replay(frames)
    assert revised.input_sha256 == original.input_sha256
    assert revised.simulator_version != original.simulator_version
    for i in (1, 2):
        attempt = revised.attempts[i]
        assert attempt.member == "primary" and attempt.skipped_priority == ("secondary",)
        assert attempt.outcome == "expired"
        assert attempt.episode.terminal_at == frames[i].bar.end + MINUTE
        assert attempt.episode.proposal == validate(
            batches[i].members[0].stdout, context(*MEMBERS[0], frames[i].bar)
        )


def test_failed_batch_retains_successful_stdout_and_late_completion(monkeypatch):
    session = fixture_schedule().on(DAY)
    bar = fixture_bar(session, session.entry_cutoff - 4 * MINUTE)
    run = member_observation._run

    def fail_one(request):
        if json.loads(request)["member"] == "secondary":
            raise subprocess.TimeoutExpired("fixture", 10)
        return run(request)

    monkeypatch.setattr(member_observation, "_run", fail_one)
    stamps = iter([bar.end, bar.end + MINUTE, bar.end + MINUTE, bar.end + 2 * MINUTE])
    batch = asyncio.run(member_observation.capture(bar, lambda: next(stamps)))
    assert batch.members[1].stdout is None
    assert batch.members[0].stdout.endswith(b"\n")
    assert batch.available_at == bar.end + 2 * MINUTE
    assert set(batch.wires()) == {"primary"}
    frame = batch.frame()
    assert frame.available_at == batch.available_at
    assert frame.replies == (("primary", batch.members[0].stdout),)
