"""PRD §16.5 cases 1–2 at the B5 decision and observation boundaries.

Orders, fills and the protective-close transport are local synthetic fixtures.
"""

import asyncio
import multiprocessing
import signal
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest

from algua.futures.journal import Fee, Fill, Order, Snapshot, paper_journal
from algua.futures.market import fixture_schedule
from algua.futures.offline_desk import ACCOUNT, EntryBlocked, Observation, decide, observe
from algua.futures.offline_smoke import fixture_bar, fixture_replies

SESSION = fixture_schedule().on(date(2025, 1, 9))  # dated early close at 14:30 UTC
BAR = fixture_bar(SESSION, SESSION.entry_cutoff - timedelta(minutes=5))
NEXT = fixture_bar(SESSION, BAR.end)
NOW = int(BAR.end.timestamp())
EMPTY = Snapshot(ACCOUNT, True, {}, (), (), ())


def decision(journal, folder, bar=BAR, snapshot=EMPTY):
    now = int(bar.end.timestamp())
    return asyncio.run(
        decide(
            journal,
            bar,
            lambda: fixture_replies(bar, folder, None),
            lambda: (now, Observation(snapshot, now, 24000)),
        )
    )


def report(journal, snapshot, stamp, ticks=24000, send_close=None):
    return observe(
        journal, SESSION, Observation(snapshot, stamp, ticks), stamp, send_close=send_close
    )


def working(legs):
    return tuple(Order(leg, "working", "synthetic/" + leg.ref) for leg in legs)


def execution(snapshot, order, sequence):
    leg = order.leg
    fill = Fill(f"exec-{sequence}", leg.ref, leg.price_ticks or 24000, sequence)
    return replace(
        snapshot,
        positions={leg.contract: snapshot.positions.get(leg.contract, 0) + leg.side},
        orders=tuple(replace(o, status="filled") if o == order else o for o in snapshot.orders),
        fills=(*snapshot.fills, fill),
        fees=(*snapshot.fees, Fee(fill.execution, 60)),
    )


def finish(snapshot):
    return replace(
        snapshot,
        orders=tuple(
            replace(o, status="cancelled") if o.status == "working" else o for o in snapshot.orders
        ),
    )


def blocked_decision(journal, folder, snapshot, code, detail, bar=NEXT):
    with pytest.raises(EntryBlocked, match=detail) as error:
        decision(journal, folder, bar, snapshot)
    assert error.value.code == code


def interrupted_desk(folder, phase, pipe):
    with paper_journal(folder / "desk", ACCOUNT) as journal:
        legs = decision(journal, folder).legs
        orders = working(legs)
        snapshot = replace(EMPTY, orders=orders)
        if phase.startswith("after_leg_"):
            count = int(phase[-1])
            # Non-transmitting prefix observed in the staging session.
            snapshot = replace(
                snapshot, orders=tuple(replace(o, status="staged") for o in orders[:count])
            )
            with pytest.raises(EntryBlocked, match="unresolved leg"):
                report(journal, snapshot, NOW + 1)
        elif phase == "mid_trade":
            snapshot = execution(snapshot, orders[0], 1)
            report(journal, snapshot, NOW + 1)
        elif phase == "acknowledged":
            report(journal, snapshot, NOW + 1)
        else:
            snapshot = EMPTY
        pipe.send((legs, snapshot))
        pipe.recv()  # parent kills us with the lock held, without connection cleanup


@pytest.mark.parametrize(
    "phase",
    [
        "before_send",
        "after_leg_1",
        "after_leg_2",
        "after_leg_3",
        "awaiting_ack",
        "acknowledged",
        "mid_trade",
    ],
)
def test_crash_reopen_and_recover_through_early_close(tmp_path, phase):
    ctx = multiprocessing.get_context("spawn")
    legs, snapshot = _crash_fixture(tmp_path, phase, ctx)
    release = int(datetime(2025, 1, 9, 14, 25, tzinfo=UTC).timestamp())
    assert legs[-1].release == release
    assert legs[0].expiry == release - 300
    orders = working(legs)
    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        blocked_decision(journal, tmp_path, snapshot, "replayed_bar", "already consumed", BAR)
        if phase == "mid_trade":
            # Reopen after the dated deadline with a modeled timer fill during downtime.
            terminal = finish(execution(snapshot, orders[-1], 2))
            report(journal, terminal, release + 300)
            report(journal, terminal, release + 301)
            assert journal.last_recovery.quiescent
            assert journal.marked_pnl({}) == -120
            assert journal.at_risk_contracts() == 0
            return
        if phase != "acknowledged":
            blocked_decision(journal, tmp_path, snapshot, "unreconciled", "unresolved leg")
            assert journal.at_risk_contracts() == 1
            if phase != "awaiting_ack":
                # Positive evidence resolves staged remnants and confirms unsent legs.
                staged = {order.leg.ref for order in snapshot.orders}
                resolved = tuple(
                    replace(o, status="cancelled")
                    if o.leg.ref in staged
                    else Order(o.leg, "unsent", None)
                    for o in orders
                )
                report(journal, replace(EMPTY, orders=resolved), NOW + 61)
                assert journal.last_recovery.quiescent and journal.at_risk_contracts() == 0
                return
            # Delayed full acknowledgement belongs to the original bracket.
            snapshot = replace(EMPTY, orders=orders)
        else:
            blocked_decision(journal, tmp_path, snapshot, "exposure", "slot occupied")
        report(journal, snapshot, NOW + 61)
        assert journal.at_risk_contracts() == 1
        # Even a fully acknowledged, unfilled parent fails the early flat deadline.
        with pytest.raises(EntryBlocked) as failure:
            report(journal, snapshot, release + 300)
        assert failure.value.code == "flat_deadline"


def _crash_fixture(folder, phase, ctx):
    parent, child = ctx.Pipe()
    with parent, child:
        process = ctx.Process(target=interrupted_desk, args=(folder, phase, child))
        process.start()
        try:
            assert parent.poll(20), "desk did not reach crash point"
            return parent.recv()
        finally:
            process.kill()
            process.join(10)
            assert process.exitcode == -signal.SIGKILL


@pytest.mark.parametrize("winner", ["S", "L", "T", "F"])
def test_competing_exits_hold_slot_until_every_sibling_terminal(tmp_path, winner):
    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        legs = decision(journal, tmp_path).legs
        orders = working(legs)
        held = execution(replace(EMPTY, orders=orders), orders[0], 1)
        report(journal, held, NOW + 1)
        assert journal.at_risk_contracts() == 1
        forced = journal.force_close(legs[0].episode)
        assert forced.group == legs[1].group and forced.side == -legs[0].side
        with pytest.raises(ValueError, match="unresolved"):
            journal.force_close(legs[0].episode)
        all_orders = (*held.orders, *working((forced,)))
        joined = replace(held, orders=all_orders)
        stamp = NOW + 2 if winner == "S" else legs[-1].release
        if winner != "S":
            report(journal, joined, stamp)
        exit_order = next(o for o in all_orders if o.leg.role == winner)
        flat = execution(joined, exit_order, 2)
        assert flat.positions == {forced.contract: 0}
        # A late F acknowledgement can follow the stop. Flatness alone never clears F.
        if winner == "S":
            missing = replace(flat, orders=flat.orders[:-1])
            blocked_decision(journal, tmp_path, missing, "unreconciled", "unresolved leg")
            assert journal.at_risk_contracts() == 1
            stamp = NOW + 60
        with pytest.raises(EntryBlocked, match="working orphaned exit"):
            report(journal, flat, stamp + 1)
        with pytest.raises(ValueError, match="unresolved"):
            journal.force_close(legs[0].episode)
        terminal = finish(flat)
        if winner == "S":
            # Even terminal orders cannot clear a missing exit commission.
            later = fixture_bar(SESSION, NEXT.end)
            blocked_decision(
                journal,
                tmp_path,
                replace(terminal, fees=held.fees),
                "unreconciled",
                "incomplete commission history",
                later,
            )
            stamp = int(later.end.timestamp())
        report(journal, terminal, stamp + 2)
        assert journal.last_recovery.quiescent and journal.at_risk_contracts() == 0
    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        report(journal, terminal, stamp + 3)
        blocked_decision(journal, tmp_path, terminal, "replayed_bar", "already consumed", BAR)
        assert journal.at_risk_contracts() == 0
        assert journal.db.execute("SELECT role FROM legs ORDER BY role").fetchall() == [
            ("F",),
            ("L",),
            ("P",),
            ("S",),
            ("T",),
        ]


@pytest.mark.parametrize(
    "fault", ["manual_flat", "second_exit", "reentry_after_stop", "reject_stop", "reject_parent"]
)
def test_adverse_history_blocks_admission_across_restart(tmp_path, fault):
    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        orders = working(decision(journal, tmp_path).legs)
        ack = replace(EMPTY, orders=orders)
        held = execution(ack, orders[0], 1)
        if fault == "reject_parent":
            event = finish(
                replace(ack, orders=(replace(orders[0], status="rejected"), *orders[1:]))
            )
            reason = "rejected"
        else:
            report(journal, held, NOW + 1)
            if fault == "manual_flat":
                event = replace(held, positions={})
                reason = "account position mismatch"
            elif fault == "reject_stop":
                event = replace(
                    held,
                    orders=(held.orders[0], replace(orders[1], status="rejected"), *orders[2:]),
                )
                reason = "unverified protection"
            else:
                stopped = execution(held, orders[1], 2)
                unexpected = orders[2] if fault == "second_exit" else held.orders[0]
                event = finish(execution(stopped, unexpected, 3))
                assert event.positions == {unexpected.leg.contract: unexpected.leg.side}
                reason = "invalid execution path"
        with pytest.raises(EntryBlocked, match=reason):
            report(journal, event, NOW + 2)
    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        blocked_decision(journal, tmp_path, event, "unreconciled", reason)
        with pytest.raises(ValueError, match="unresolved"):
            journal.force_close(orders[0].leg.episode)


@pytest.mark.parametrize("legacy", [False, True])
def test_daily_limit_close_rejected_while_stop_rests(tmp_path, legacy):
    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        legs = decision(journal, tmp_path).legs
        group = f"probe-{legs[0].episode}"
        if legacy:
            # A pre-B1-alignment journal may still own live synthetic protection.
            group = legs[0].episode + "/G"
            with journal.db:
                journal.db.execute("UPDATE legs SET grp=? WHERE role!='P'", (group,))
            legs = tuple(replace(leg, group=group) if leg.parent else leg for leg in legs)
        orders = working(legs)
        held = execution(replace(EMPTY, orders=orders), orders[0], 1)
        sent = []
        with pytest.raises(EntryBlocked, match="daily") as limit:
            report(journal, held, NOW + 1, ticks=23670, send_close=sent.append)
        assert limit.value.code == "account_limit"
        (forced,) = sent
        assert limit.value.incident == {
            "limit": "daily",
            "episode": forced.episode,
            "close_ref": forced.ref,
            "dispatch": "awaiting_evidence",
        }
        assert forced.group == legs[1].group == legs[2].group == legs[3].group
        assert forced.group == group and forced.oca_type == 1
        assert forced.parent is None and forced.transmit and forced.side == -legs[0].side
        rejected = replace(held, orders=(*held.orders, Order(forced, "rejected", forced.ref)))
        with pytest.raises(EntryBlocked, match="rejected"):
            report(journal, rejected, NOW + 2)
        with pytest.raises(ValueError, match="unresolved"):
            journal.force_close(legs[0].episode)
        stop_won = finish(execution(rejected, orders[1], 2))
    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        blocked_decision(journal, tmp_path, stop_won, "unreconciled", "rejected")
        assert journal.at_risk_contracts() == 0


@pytest.mark.parametrize("unknown", [True, False])
def test_close_dispatch_reserved_before_send_and_never_retried(tmp_path, unknown):
    path = tmp_path / "desk"
    sent = []
    with paper_journal(path, ACCOUNT) as journal:
        orders = working(decision(journal, tmp_path).legs)
        held = execution(replace(EMPTY, orders=orders), orders[0], 1)

        def transport(leg):
            with closing(sqlite3.connect(path)) as reader:
                assert reader.execute("SELECT ref FROM legs WHERE role='F'").fetchall() == [
                    (leg.ref,)
                ]
            sent.append(leg)
            if unknown:
                raise TimeoutError

        # Stressed-only daily breach blocks entries without requesting an exit.
        with pytest.raises(EntryBlocked, match="daily"):
            report(journal, held, NOW + 1, ticks=23700, send_close=transport)
        assert sent == []
        with pytest.raises(EntryBlocked) as failure:
            asyncio.run(
                decide(
                    journal,
                    NEXT,
                    lambda: fixture_replies(NEXT, tmp_path, None),
                    lambda: (NOW + 60, Observation(held, NOW + 60, 23670)),
                    send_close=transport,
                )
            )
        assert failure.value.code == ("close_send_unknown" if unknown else "account_limit")
        assert failure.value.incident["dispatch"] == ("unknown" if unknown else "awaiting_evidence")
        (forced,) = sent
        with pytest.raises(EntryBlocked, match="unresolved leg"):
            report(journal, held, NOW + 61, ticks=23670, send_close=transport)

    with paper_journal(path, ACCOUNT) as journal:
        with pytest.raises(EntryBlocked, match="unresolved leg"):
            report(journal, held, NOW + 62, ticks=23670, send_close=sent.append)
        joined = replace(held, orders=(*held.orders, *working((forced,))))
        with pytest.raises(EntryBlocked, match="daily"):
            report(journal, joined, NOW + 63, ticks=23670, send_close=sent.append)
        terminal = finish(execution(joined, joined.orders[-1], 2))
        with pytest.raises(EntryBlocked, match="daily"):
            report(journal, terminal, NOW + 64, send_close=sent.append)
        assert journal.last_recovery.quiescent and sent == [forced]


@pytest.mark.parametrize("fault", ["missing_fee", "position", "protection", "stale"])
def test_unverified_daily_breach_cannot_dispatch(tmp_path, fault):
    with paper_journal(tmp_path / "desk", ACCOUNT) as journal:
        orders = working(decision(journal, tmp_path).legs)
        held = execution(replace(EMPTY, orders=orders), orders[0], 1)
        if fault == "missing_fee":
            held = replace(held, fees=())
        elif fault == "position":
            held = replace(held, positions={})
        elif fault == "protection":
            held = replace(held, orders=held.orders[:-1])
        sent = []
        stamp = NOW + 1
        with pytest.raises(EntryBlocked) as failure:
            observe(
                journal,
                SESSION,
                Observation(held, stamp, 23670),
                stamp + (61 if fault == "stale" else 0),
                send_close=sent.append,
            )
        assert failure.value.code == ("stale_mark" if fault == "stale" else "unreconciled")
        assert not sent and not journal.db.execute("SELECT 1 FROM legs WHERE role='F'").fetchall()
