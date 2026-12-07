import asyncio
import json
from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest

from algua.futures.journal import Fee, Fill, Order, Snapshot, paper_journal
from algua.futures.market import fixture_schedule
from algua.futures.offline_desk import ACCOUNT, EntryBlocked, Observation, decide, observe
from algua.futures.offline_smoke import fixture_bar, fixture_replies, smoke

SESSION = fixture_schedule().on(date(2026, 3, 16))
BAR = fixture_bar(SESSION, SESSION.opens_at + timedelta(hours=1))
NOW = int(BAR.end.timestamp())
OPEN = Observation(Snapshot(ACCOUNT, True, {}, (), (), ()), NOW, 24000)


def run(journal, tmp_path, bar=BAR, event=OPEN, mutate=None, now=NOW):
    async def collect():
        replies = await fixture_replies(bar, tmp_path, None)
        if mutate:
            mutate(replies)
        return replies

    return asyncio.run(decide(journal, bar, collect, lambda: (now, event)))


@pytest.mark.parametrize(
    "patch",
    [
        {"episode": "yesterday"},
        {"contract": "MESU2027"},
        {"target_ticks": 24001},
        {"stop_ticks": 25000},
        {"entry_ticks": 24000.25},
        {"target_ticks": float("nan")},
    ],
)
def test_invalid_lower_priority_member_blocks_entire_bar_and_retry(tmp_path, patch):
    def corrupt(replies):
        wire = json.loads(replies["secondary"])
        replies["secondary"] = json.dumps(wire | patch).encode()

    path = tmp_path / "desk"
    with paper_journal(path, ACCOUNT) as journal, pytest.raises(EntryBlocked) as failure:
        run(journal, tmp_path, mutate=corrupt)
    assert failure.value.code == "invalid_proposal"
    with paper_journal(path, ACCOUNT) as journal:
        with pytest.raises(EntryBlocked) as failure:
            run(journal, tmp_path)
        assert failure.value.code == "replayed_bar"
        assert journal.at_risk_contracts() == 0


@pytest.mark.parametrize(
    ("bar", "event", "now", "code"),
    [
        (replace(BAR, source="unreviewed"), OPEN, NOW, "invalid_bar"),
        (
            replace(BAR, contract=fixture_schedule().on(date(2026, 3, 13)).contract),
            OPEN,
            NOW,
            "invalid_bar",
        ),
        (BAR, OPEN, NOW - 1, "stale_bar"),
        (BAR, OPEN, NOW + 60, "stale_bar"),
        (BAR, replace(OPEN, at=NOW - 61), NOW, "stale_mark"),
        (BAR, replace(OPEN, snapshot=replace(OPEN.snapshot, complete=False)), NOW, "unreconciled"),
        (
            BAR,
            replace(OPEN, snapshot=replace(OPEN.snapshot, positions={42: 1})),
            NOW,
            "unreconciled",
        ),
    ],
)
def test_untrusted_inputs_fail_closed(tmp_path, bar, event, now, code):
    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        with pytest.raises(EntryBlocked) as failure:
            run(journal, tmp_path, bar, event, now=now)
        assert failure.value.code == code
        assert journal.at_risk_contracts() == 0


def test_workers_first_receive_the_1530_bar_at_1531(tmp_path):
    bar = fixture_bar(SESSION, datetime.fromisoformat("2026-03-16T15:30:00Z"))
    now = int(bar.start.timestamp()) + 1
    calls = []

    async def collect():
        calls.append(now)
        return await fixture_replies(bar, tmp_path, None)

    def latest():
        return now, replace(OPEN, at=now)

    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        with pytest.raises(EntryBlocked, match="has not closed"):
            asyncio.run(decide(journal, bar, collect, latest))
        assert calls == []
        now = int(bar.end.timestamp())
        assert asyncio.run(decide(journal, bar, collect, latest)).member == "primary"
        assert calls == [now]


@pytest.mark.parametrize("filled", [False, True])
def test_restart_blocks_working_or_exposed_slot_and_timer_alerts(tmp_path, filled):
    path = tmp_path / "desk"
    with paper_journal(path, ACCOUNT) as journal:
        legs = run(journal, tmp_path).legs
    orders = tuple(Order(leg, "working", leg.ref) for leg in legs)
    snapshot = replace(OPEN.snapshot, orders=orders)
    if filled:
        parent = legs[0]
        snapshot = replace(
            snapshot,
            positions={parent.contract: 1},
            orders=(replace(orders[0], status="filled"), *orders[1:]),
            fills=(Fill("x", parent.ref, 24000, 1),),
            fees=(Fee("x", 60),),
        )
    next_bar = fixture_bar(SESSION, BAR.end)
    with paper_journal(path, ACCOUNT) as journal:
        with pytest.raises(EntryBlocked) as failure:
            run(journal, tmp_path, next_bar, Observation(snapshot, NOW + 60, 24000), now=NOW + 60)
        assert failure.value.code == "exposure"
        deadline = int(SESSION.flat_check.timestamp())
        with pytest.raises(EntryBlocked) as failure:
            observe(journal, SESSION, Observation(snapshot, deadline, 24000), deadline)
        assert failure.value.code == "flat_deadline"
        assert journal.at_risk_contracts() == 1


def test_broker_event_while_worker_pending_blocks_admission(tmp_path):
    async def exercise(journal):
        event = OPEN
        waiting, release = asyncio.Event(), asyncio.Event()

        async def collect():
            waiting.set()
            await release.wait()
            return await fixture_replies(BAR, tmp_path, None)

        task = asyncio.create_task(decide(journal, BAR, collect, lambda: (NOW, event)))
        await waiting.wait()
        event = replace(OPEN, snapshot=replace(OPEN.snapshot, complete=False))
        with pytest.raises(EntryBlocked, match="incomplete account history"):
            observe(journal, SESSION, event, NOW)
        release.set()
        with pytest.raises(EntryBlocked, match="incomplete account history"):
            await task

    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        asyncio.run(exercise(journal))
        assert journal.at_risk_contracts() == 0


@pytest.mark.parametrize(
    "day", [date(2025, 1, 9), date(2026, 3, 6), date(2026, 3, 9), date(2026, 3, 16)]
)
def test_synthetic_replay_uses_dated_timer_and_next_minute(day):
    session = fixture_schedule().on(day)
    result = smoke(day)
    assert result["member"] == "primary" and result["skipped_priority"] == ["secondary"]
    assert result["entry_minute"] == result["decision_close"] > result["decision_bar_start"]
    assert result["exit_minute"] == session.timed_exit.isoformat()
    assert result["contract"] == session.contract.symbol
    assert result["staged_roles"] == ["P", "S", "L", "T"]
    assert result["net_cents"] == -245 and result["quiescent"]
    assert result["mode"] == "synthetic_offline" and result["broker_sends"] == 0
    assert not result["evidence_admitted"]


def test_gap_stop_journal_matches_h3_slippage_and_fees():
    result = smoke(SESSION.trade_date, scenario="gap_stop")
    assert result["outcome"] == "stop"
    assert result["net_cents"] == -(31 * 125 + 120) and result["quiescent"]


def test_late_worker_reply_cannot_admit_superseded_bar(tmp_path):
    now = NOW

    async def collect():
        nonlocal now
        now += 60
        return await fixture_replies(BAR, tmp_path, None)

    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        with pytest.raises(EntryBlocked) as failure:
            asyncio.run(decide(journal, BAR, collect, lambda: (now, OPEN)))
        assert failure.value.code == "stale_bar"
        assert journal.at_risk_contracts() == 0


@pytest.mark.parametrize("both_flat", [False, True])
def test_flat_member_yields_priority(tmp_path, both_flat):
    def flatten(replies):
        for member in list(replies) if both_flat else ["primary"]:
            wire = json.loads(replies[member])
            for field in ("entry_ticks", "stop_ticks", "target_ticks"):
                del wire[field]
            replies[member] = json.dumps(wire | {"side": "flat"}).encode()

    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        decision = run(journal, tmp_path, mutate=flatten)
        assert decision.member == (None if both_flat else "secondary")
        assert decision.skipped_priority == ()
        assert journal.at_risk_contracts() == (0 if both_flat else 1)


def test_missing_member_and_unacknowledged_restart(tmp_path):
    with paper_journal(tmp_path / "missing", ACCOUNT) as journal:
        with pytest.raises(EntryBlocked) as failure:
            run(journal, tmp_path, mutate=lambda replies: replies.pop("secondary"))
        assert failure.value.code == "missing_proposal"

    path = tmp_path / "interrupted"
    with paper_journal(path, ACCOUNT) as journal:
        assert len(run(journal, tmp_path).legs) == 4
    with paper_journal(path, ACCOUNT) as journal:
        with pytest.raises(EntryBlocked) as failure:
            run(
                journal,
                tmp_path,
                fixture_bar(SESSION, BAR.end),
                replace(OPEN, at=NOW + 60),
                now=NOW + 60,
            )
        assert failure.value.code == "unreconciled"
        assert journal.at_risk_contracts() == 1
