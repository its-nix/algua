import asyncio
import json
from dataclasses import FrozenInstanceError, replace
from datetime import date, timedelta, timezone

import pytest

from algua.futures import simulator
from algua.futures.desk_replay import Frame, replay
from algua.futures.journal import Order, Snapshot, paper_journal
from algua.futures.market import fixture_schedule
from algua.futures.offline_desk import ACCOUNT, MEMBERS, EntryBlocked, Observation, decide
from algua.futures.offline_smoke import fixture_bar
from algua.futures.synthetic_worker import fixture_reply

MINUTE = timedelta(minutes=1)


def decision(bar, *, flat=()):
    wires = []
    # Arrival order deliberately differs from desk priority.
    for member in ("secondary", "primary"):
        obj = fixture_reply(member, f"{member}/{bar.end.isoformat()}", bar.contract.symbol, 24000)
        if member in flat:
            obj["side"] = "flat"
            for field in ("stop_ticks", "target_ticks", "entry_ticks"):
                del obj[field]
        wires.append((member, json.dumps(obj).encode()))
    return Frame(bar, tuple(wires), available_at=bar.end)


def tape():
    frames = []
    for day in (6, 9, 13, 16):
        session = fixture_schedule().on(date(2026, 3, day))
        start = session.entry_cutoff - 4 * MINUTE
        # An explicit no-trade close, then an absent minute while the desk is flat.
        frames.append(decision(replace(fixture_bar(session, start - 2 * MINUTE), volume=0)))
        frames.append(decision(fixture_bar(session, start), flat=("primary", "secondary")))
        frames.append(
            decision(fixture_bar(session, start + MINUTE), flat=("primary",) if day == 16 else ())
        )
        frames.append(decision(fixture_bar(session, start + 2 * MINUTE)))
        cursor = start + 3 * MINUTE
        while cursor < session.entry_expiry:
            frames.append(Frame(fixture_bar(session, cursor)))
            cursor += MINUTE
    return tuple(frames)


async def execute_decision(frame, snapshot, journal, members=MEMBERS):
    assert frame.available_at is not None
    now = int(min(frame.bar.end, frame.available_at).timestamp())

    async def collect():
        nonlocal now
        now = int(frame.available_at.timestamp())
        return dict(frame.replies)

    return await decide(
        journal,
        frame.bar,
        collect,
        lambda: (now, Observation(snapshot, now, 24000)),
        members=members,
    )


def execute(frames, journal):
    # Independent synthetic venue script: untouched limits work until dated expiry.
    orders = ()
    expiry = None
    trace = []
    for frame in frames:
        bar = frame.bar
        if expiry and bar.end >= expiry:
            orders = tuple(replace(order, status="cancelled") for order in orders)
            expiry = None
        if frame.replies is None:
            continue
        snapshot = Snapshot(ACCOUNT, True, {}, orders, (), ())
        try:
            result = asyncio.run(execute_decision(frame, snapshot, journal))
        except EntryBlocked as exc:
            trace.append((bar.end, None, None, (), exc.code))
            continue
        if result.legs:
            parent, stop, target, timer = result.legs
            assert parent.side == (1 if result.proposal.side == "long" else -1)
            assert parent.contract == int(bar.contract.contract_month.replace("-", ""))
            assert parent.expiry == int(bar.session.entry_expiry.timestamp())
            assert timer.release == int(bar.session.timed_exit.timestamp())
            assert (parent.price_ticks, stop.price_ticks, target.price_ticks) == (
                result.proposal.entry_ticks,
                result.proposal.stop_ticks,
                result.proposal.target_ticks,
            )
            expiry = bar.session.entry_expiry
            orders += tuple(Order(leg, "working", leg.ref) for leg in result.legs)
        trace.append(
            (
                bar.end,
                result.member,
                result.proposal,
                result.skipped_priority,
                "staged" if result.legs else "flat",
            )
        )
    assert journal.reconcile(Snapshot(ACCOUNT, True, {}, orders, (), ())).quiescent
    return trace


def test_backtester_and_executor_independently_decide_the_same_tape(tmp_path):
    frames = tape()
    historical = replay(frames)
    # Baseline tape identity from before the roster became an explicit input.
    assert (
        historical.input_sha256
        == "ba7d70c8e7eb6154d498a2f078049265728df835cf2f7f5af1b6850a92ffc80a"
    )
    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        executor = execute(frames, journal)
    assert executor == [
        (
            a.close,
            a.member,
            a.episode.proposal if a.episode else None,
            a.skipped_priority,
            "staged" if a.episode else a.outcome,
        )
        for a in historical.attempts
    ]
    assert [a.outcome for a in historical.attempts] == [
        "invalid_bar",
        "flat",
        "expired",
        "exposure",
    ] * 4
    entries = [a for a in historical.attempts if a.episode]
    assert [(a.member, a.skipped_priority) for a in entries] == [
        ("primary", ("secondary",))
    ] * 3 + [("secondary", ())]
    assert [a.close.hour for a in entries] == [20, 19, 19, 19]
    assert [a.episode.contract.symbol for a in entries] == ["MESH2026"] * 3 + ["MESM2026"]
    assert all(a.episode.entry is None and a.episode.exit is None for a in entries)


@pytest.mark.parametrize(
    ("members", "winner"),
    [
        ((("secondary", 2000), ("primary", 2500)), "secondary"),
        ((("secondary", 2000), ("primary", 1999)), None),
        ((("primary", 2500), ("secondary", 1999)), None),
    ],
)
def test_decision_and_replay_apply_explicit_priority_and_member_caps(tmp_path, members, winner):
    frames = tape()
    baseline = replay(frames)
    result = replay(frames, members=members)
    assert result.input_sha256 != baseline.input_sha256
    attempt = result.attempts[2]
    assert attempt.member == winner
    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        snapshot = Snapshot(ACCOUNT, True, {}, (), (), ())
        decision = execute_decision(frames[2], snapshot, journal, members)
        if winner is None:
            with pytest.raises(EntryBlocked) as error:
                asyncio.run(decision)
            assert error.value.code == attempt.outcome == "invalid_proposal"
        else:
            staged = asyncio.run(decision)
            assert staged.member == winner
            assert staged.skipped_priority == attempt.skipped_priority == ("primary",)


def test_replay_starts_from_immutable_inputs_after_simulator_change(monkeypatch):
    frames = tape()
    original = replay(frames)
    assert replay(tape()) == original
    assert (
        original.input_sha256
        != replay(
            frames[:-1] + (replace(frames[-1], bar=replace(frames[-1].bar, volume=2)),)
        ).input_sha256
    )
    member, wire = frames[2].replies[0]
    mutable = bytearray(wire)
    captured = Frame(frames[2].bar, ((member, mutable),))
    mutable.clear()
    assert captured.replies == ((member, wire),)
    with pytest.raises(FrozenInstanceError):
        frames[2].replies = ()
    # Even a byte change to a losing member's wire changes the input identity.
    changed = replace(frames[2], replies=((member, wire + b" "), frames[2].replies[1]))
    assert replay((*frames[:2], changed, *frames[3:])).input_sha256 != original.input_sha256

    # A synthetic model revision expires untouched orders after one minute. Previously
    # occupied decisions now compete and run through H3 from their original inputs.
    h3 = simulator.simulate

    def short_expiry(member, proposal, bar, following):
        episode = h3(member, proposal, bar, following)
        assert episode.outcome == "expired"
        return replace(episode, terminal_at=bar.end + MINUTE)

    with monkeypatch.context() as patch:
        patch.setattr(simulator, "VERSION", "fixture-short-expiry")
        patch.setattr(simulator, "simulate", short_expiry)
        revised = replay(frames)
        assert replay(tape()) == revised
        assert revised.input_sha256 == original.input_sha256
        assert revised.simulator_version != original.simulator_version
        assert [a.outcome for a in revised.attempts] == [
            "invalid_bar",
            "flat",
            "expired",
            "expired",
        ] * 4
        assert all(
            a.episode.version == revised.simulator_version for a in revised.attempts if a.episode
        )
    assert replay(frames) == original


def test_missing_minute_with_pending_order_prevents_replay():
    frames = tape()
    with pytest.raises(ValueError, match="missing or out-of-order episode minute"):
        replay(frames[:3] + frames[4:])


def test_selected_bracket_on_price_gap_uses_following_minute(tmp_path):
    session = fixture_schedule().on(date(2026, 3, 16))
    frame = decision(fixture_bar(session, session.entry_cutoff - 3 * MINUTE))
    following = fixture_bar(session, frame.bar.end, low=23970)
    gap = replace(following, open=following.low)
    (attempt,) = replay((frame, Frame(gap))).attempts

    async def collect():
        return dict(frame.replies)

    now = int(frame.bar.end.timestamp())
    event = Observation(Snapshot(ACCOUNT, True, {}, (), (), ()), now, 24000)
    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        staged = asyncio.run(decide(journal, frame.bar, collect, lambda: (now, event)))

    assert attempt.member == staged.member == "primary"
    assert attempt.skipped_priority == staged.skipped_priority == ("secondary",)
    episode = attempt.episode
    assert episode.proposal == staged.proposal
    assert episode.outcome == "stop"
    assert episode.entry == simulator.Fill(frame.bar.end, staged.legs[0].price_ticks)
    assert episode.exit == simulator.Fill(frame.bar.end, 23969)


@pytest.mark.parametrize(
    ("seconds_to_cutoff", "delay", "outcome"),
    [
        (120, -1, "stale_bar"),
        (120, 59, "flat"),
        (120, 60, "stale_bar"),
        (60, 60, "stale_bar"),
        (0, 0, "entry_cutoff"),
    ],
)
def test_decision_clock_matches_executor(tmp_path, seconds_to_cutoff, delay, outcome):
    session = fixture_schedule().on(date(2025, 1, 9))  # exceptional early close
    bar = fixture_bar(session, session.entry_cutoff - timedelta(seconds=seconds_to_cutoff) - MINUTE)
    frame = replace(
        decision(bar, flat=("primary", "secondary")),
        available_at=bar.end + timedelta(seconds=delay),
    )
    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        assert execute((frame,), journal)[0][-1] == outcome
    assert replay((frame,)).attempts[0].outcome == outcome


@pytest.mark.parametrize("defect", ["source", "source_timestamp", "contract"])
def test_invalid_decision_continues_but_invalid_episode_evidence_aborts(tmp_path, defect):
    session = fixture_schedule().on(date(2026, 3, 6))
    first = decision(fixture_bar(session, session.entry_cutoff - 5 * MINUTE))
    bar = fixture_bar(session, first.bar.end)
    mutations = {
        "source": "other-fixture",
        "source_timestamp": bar.end - MINUTE,
        "contract": fixture_schedule().on(date(2026, 3, 16)).contract,
    }
    bad = replace(bar, **{defect: mutations[defect]})
    following = decision(fixture_bar(bar.session, bar.end), flat=("primary", "secondary"))
    frames = (decision(bad), following)
    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        assert [row[-1] for row in execute(frames, journal)] == ["invalid_bar", "flat"]
    assert [a.outcome for a in replay(frames).attempts] == ["invalid_bar", "flat"]
    for evidence in (decision(bad), Frame(bad)):
        with pytest.raises(ValueError, match="trusted synthetic"):
            replay((first, evidence))


def test_hash_binds_observation_time_and_canonical_exact_wires():
    frame = tape()[1]

    def digest(item):
        return replay((item,)).input_sha256

    assert digest(frame) == digest(replace(frame, replies=frame.replies[::-1]))
    # Original fixtures captured all members instantaneously at the close.
    assert digest(frame) == digest(Frame(frame.bar, frame.replies))
    later = replace(frame, available_at=frame.bar.end + timedelta(microseconds=1))
    assert digest(frame) != digest(later)
    offset = timezone(timedelta(hours=3))
    assert digest(later) == digest(
        replace(later, available_at=later.available_at.astimezone(offset))
    )
    with pytest.raises(ValueError, match="timezone"):
        replace(frame, available_at=frame.bar.end.replace(tzinfo=None))
    extra = (("unknown-b", b"\xff"), ("unknown-a", b""))
    unknown = replace(frame, replies=extra + frame.replies)
    assert replay((unknown,)).attempts[0].outcome == "missing_proposal"
    assert digest(unknown) == digest(replace(unknown, replies=unknown.replies[::-1]))
    assert digest(unknown) != digest(replace(unknown, replies=extra[1:] + frame.replies))
    assert digest(unknown) != digest(
        replace(unknown, replies=(("unknown-b", b""),) + unknown.replies[1:])
    )


@pytest.mark.parametrize("outcome", ["missing_proposal", "invalid_proposal", "stale_bar"])
def test_refusal_leaves_next_decision_free(tmp_path, outcome):
    frames = tape()
    frame = frames[1]
    if outcome == "missing_proposal":
        frame = replace(frame, replies=frame.replies[:1])
    elif outcome == "invalid_proposal":
        frame = replace(frame, replies=(("secondary", b"bad"), frame.replies[1]))
    else:
        frame = replace(frame, available_at=frame.bar.end + MINUTE)
    # The independent observer may finish late even when the desk refuses
    # exposure before collection. That batch is retained for rule-change replay.
    busy = replace(frames[3], available_at=frames[3].bar.end + MINUTE)
    frames = (frame, frames[2], busy, *frames[4:])
    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        executor = execute(frames, journal)
    assert [row[-1] for row in executor[:3]] == [outcome, "staged", "exposure"]
    assert [a.outcome for a in replay(frames).attempts[:3]] == [outcome, "expired", "exposure"]


def gap_tape(day, gap_ticks):
    from algua.futures.market import MES_TICK_SIZE

    session = fixture_schedule().on(date(2026, 3, day))
    first = decision(fixture_bar(session, session.entry_cutoff - 5 * MINUTE))
    held = decision(fixture_bar(session, first.bar.end, low=23999))
    gap = fixture_bar(session, held.bar.end, low=24000 - gap_ticks)
    second = decision(replace(gap, open=(24000 - gap_ticks) * MES_TICK_SIZE))
    # Every later independent long or short can resolve, including refused entries.
    both = fixture_bar(session, second.bar.end, low=23970)
    return first, held, second, Frame(replace(both, high=24030 * MES_TICK_SIZE))


def test_gap_books_loss_and_fees_before_decision_and_keeps_member_observations():
    from algua.futures.member_observation import Batch, MemberReply
    from algua.futures.observation_accounting import session_accounting

    frames = gap_tape(6, 400)
    batches = tuple(
        Batch(
            frame.bar,
            tuple(
                MemberReply(member, b"", wire, frame.bar.end, True)
                for member, wire in (frame.replies or ())
            ),
            frame.bar.end,
        )
        for frame in frames
    )
    result = replay(tuple(batch.frame() for batch in batches))
    assert [a.outcome for a in result.attempts[:3]] == ["stop", "exposure", "account_limit"]
    report = session_accounting(batches, result.attempts, members=MEMBERS)
    assert report["desk_before_overhead_cents"] == -50245
    assert report["executable_desk_net_cents"] == -50995
    blocked = [e for e in report["modeled_member_episodes"] if e["desk"] == "account_limit"]
    assert [(e["member"], e["outcome"]) for e in blocked] == [
        ("secondary", "stop"),
        ("primary", "stop"),
    ]


def test_projected_entry_stress_blocks_before_observed_floor():
    result = replay(gap_tape(6, 300))
    assert [a.outcome for a in result.attempts] == ["stop", "exposure", "stage_blocked"]


def test_new_session_resets_daily_loss_but_retains_pilot_loss():
    first = gap_tape(6, 400)
    second = gap_tape(9, 100)
    result = replay((*first, *second, *gap_tape(13, 100)))
    assert [a.outcome for a in result.attempts] == [
        "stop",
        "exposure",
        "account_limit",
        "stop",
        "exposure",
        "account_limit",
        "account_limit",
        "account_limit",
        "account_limit",
    ]


def test_open_position_without_traded_minute_mark_fails_closed():
    first, held, second, _ = gap_tape(6, 400)
    missing = Frame(replace(second.bar, volume=0))
    stop = Frame(
        replace(
            second.bar,
            start=second.bar.end,
            end=second.bar.end + MINUTE,
            source_timestamp=second.bar.end + MINUTE,
        )
    )
    with pytest.raises(ValueError, match="missing or invalid MES mark"):
        replay((first, held, missing, stop))


def test_price_only_open_mark_sets_peak_before_short_rebounds_to_stop():
    from algua.futures.market import MES_TICK_SIZE

    session = fixture_schedule().on(date(2026, 3, 6))
    first = decision(fixture_bar(session, session.entry_cutoff - 5 * MINUTE), flat=("primary",))
    wires = dict(first.replies)
    wires["secondary"] = json.dumps(
        json.loads(wires["secondary"]) | {"target_ticks": 22000}
    ).encode()
    first = replace(first, replies=tuple(wires.items()))
    fill = fixture_bar(session, first.bar.end)
    fill = replace(fill, high=24001 * MES_TICK_SIZE)
    peak = fixture_bar(session, fill.end, low=22790)
    peak = replace(peak, close=peak.low)
    stop = fixture_bar(session, peak.end)
    stop = replace(stop, high=24020 * MES_TICK_SIZE)
    first_attempt, second = replay((first, Frame(fill), Frame(peak), decision(stop))).attempts
    assert first_attempt.episode.net_dollars * 100 == -2245
    assert second.outcome == "account_limit"
