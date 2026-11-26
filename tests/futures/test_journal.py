from dataclasses import replace
from datetime import date

import pytest

from algua.futures.account import AccountMark, Stress
from algua.futures.journal import Bracket, Fee, Fill, Order, Snapshot, paper_journal

MARK = AccountMark(date(2026, 11, 23), 1000, 1_000_000, 0, 0)
LONG = Bracket(24000, 23980, 24040, 1800, 1900)
STRESS = Stress(1, 2500, 1000, 125, 200_000)


def echo(leg, status):
    return Order(leg, status, None if status == "unsent" else "venue/" + leg.ref)


def stage(journal, episode):
    return journal.stage(episode, 123, 1, MARK, STRESS, bracket=LONG, now=1000, max_age=5)


EMPTY = Snapshot("paper", True, {}, (), (), ())


@pytest.mark.parametrize("observed", range(5))
def test_interrupted_staging_never_reissues(tmp_path, observed):
    path = tmp_path / "paper.db"
    with paper_journal(path, "paper") as journal:
        assert journal.reconcile(EMPTY).quiescent
        legs = stage(journal, "e1")
        with pytest.raises(BlockingIOError), paper_journal(path, "paper"):
            pytest.fail("second owner acquired lock")
    with paper_journal(path, "paper") as journal:
        orders = tuple(echo(leg, "working") for leg in legs[:observed])
        assert not journal.reconcile(replace(EMPTY, orders=orders)).quiescent
        with pytest.raises(ValueError):
            stage(journal, "e2")
        with pytest.raises(ValueError):
            journal.change_package("replacement")


def test_round_trip_duplicates_late_fee_and_account_wide_drift(tmp_path):
    with paper_journal(tmp_path / "paper.db", "paper") as journal:
        journal.reconcile(EMPTY)
        p, s, target, t = stage(journal, "e1")
        fills = (Fill("buy", p.ref, 24000, 1), Fill("sell", s.ref, 23980, 2))
        orders = (
            echo(p, "filled"),
            echo(s, "filled"),
            echo(target, "cancelled"),
            echo(t, "pending_cancel"),
        )
        seen = replace(
            EMPTY, orders=orders, fills=fills[::-1] + fills, fees=(Fee("buy", 61), Fee("buy", 61))
        )
        assert not journal.reconcile(seen).quiescent
        terminal = replace(seen, orders=(*orders[:3], echo(t, "cancelled")))
        assert not journal.reconcile(terminal).quiescent
        complete = replace(terminal, fees=(*seen.fees, Fee("sell", 61)))
        assert journal.reconcile(complete).quiescent
        assert journal.reconcile(complete).quiescent
        assert journal.marked_pnl({}) == -2622  # 20 MES ticks plus two commissions
        journal.change_package("replacement")
        with pytest.raises(ValueError):
            stage(journal, "e1")
        for bad in (
            replace(complete, positions={999: -1}),
            replace(complete, complete=False),
            replace(complete, orders=(*orders, echo(replace(p, ref="manual"), "working"))),
            replace(complete, fills=()),
            replace(complete, account="other"),
        ):
            assert not journal.reconcile(bad).quiescent


def test_forced_close_unknown_send_preserves_group(tmp_path):
    path = tmp_path / "desk.db"
    with paper_journal(path, "paper") as journal:
        journal.reconcile(EMPTY)
        p, s, target, t = journal.stage(
            "episode",
            111,
            -1,
            MARK,
            STRESS,
            bracket=replace(LONG, stop=24020, target=23960),
            now=1000,
            max_age=5,
        )
        opened = replace(
            EMPTY,
            positions={111: -1},
            orders=(echo(p, "filled"), *(echo(x, "working") for x in (s, target, t))),
            fills=(Fill("entry", p.ref, 24000, 1),),
            fees=(Fee("entry", 62),),
        )
        assert not journal.reconcile(opened).problems
        assert journal.marked_pnl({111: 23999}) == 63
        f = journal.force_close("episode")
        assert f.group == s.group and f.parent is None and f.side == 1
    with paper_journal(path, "paper") as journal:
        assert journal.reconcile(opened).problems
        with pytest.raises(ValueError):
            journal.force_close("episode")


def test_stress_includes_unknown_parent_and_never_credits_attached_exits(tmp_path):
    from algua.futures.account import assess

    with paper_journal(tmp_path / "paper.db", "paper") as journal:
        journal.reconcile(EMPTY)
        stage(journal, "pending")
        near = replace(MARK, at=1001, equity=963_625)
        result = assess(journal, near, replace(STRESS, proposed=0), now=1001, max_age=5)
        assert result.stressed == 960_000 and result.breaches == ("daily",)
        assert not result.observed
        assert journal.at_risk_contracts() == 1


def test_entry_rejects_stale_mark_and_actual_daily_limit(tmp_path):
    with paper_journal(tmp_path / "paper.db", "paper") as j:
        j.reconcile(EMPTY)
        with pytest.raises(ValueError, match="stale"):
            j.stage("attempt", 123, 1, MARK, STRESS, bracket=LONG, now=1006, max_age=5)
        from algua.futures.account import assess

        assess(j, MARK, STRESS, now=1000, max_age=5)
        with pytest.raises(ValueError, match="daily"):
            j.stage(
                "attempt",
                123,
                1,
                replace(MARK, at=1001, equity=960_000),
                STRESS,
                bracket=LONG,
                now=1001,
                max_age=5,
            )
        assert j.reconcile(EMPTY).quiescent


@pytest.mark.parametrize(
    "fault",
    [
        "conflicting_fee",
        "conflicting_fill",
        "exit_before_entry",
        "reused_broker_id",
        "wrong_group",
        "rejected",
    ],
)
def test_fault_never_admits_replacement(tmp_path, fault):
    with paper_journal(tmp_path / "paper.db", "paper") as j:
        j.reconcile(EMPTY)
        parent, stop, target, timer = stage(j, "episode")
        orders = (
            echo(parent, "filled"),
            echo(stop, "filled"),
            echo(target, "cancelled"),
            echo(timer, "cancelled"),
        )
        fills = (Fill("entry", parent.ref, 24000, 1), Fill("exit", stop.ref, 23980, 2))
        fees = (Fee("entry", 50), Fee("exit", 50))
        if fault == "conflicting_fee":
            fees += (Fee("exit", 60),)
        elif fault == "conflicting_fill":
            fills += (replace(fills[1], ticks=23970),)
        elif fault == "exit_before_entry":
            fills = (replace(fills[0], sequence=3), fills[1])
        elif fault == "reused_broker_id":
            orders = (*orders[:3], replace(orders[3], broker_id=orders[0].broker_id))
        elif fault == "wrong_group":
            orders = (*orders[:3], echo(replace(timer, group="other"), "cancelled"))
        else:
            orders = (*orders[:3], echo(timer, "rejected"))
        assert j.reconcile(replace(EMPTY, orders=orders, fills=fills, fees=fees)).problems
        with pytest.raises(ValueError):
            j.change_package("new")


def test_process_death_after_intent_commit(tmp_path):
    import os
    from multiprocessing import get_context

    # Child never unwinds the context manager and never receives a send acknowledgement.
    child = get_context("spawn").Process(target=_crash_after_stage, args=(tmp_path, os.EX_TEMPFAIL))
    child.start()
    child.join(10)
    assert child.exitcode == os.EX_TEMPFAIL
    with paper_journal(tmp_path / "paper.db", "paper") as j:
        assert len(j.reconcile(EMPTY).problems) == 4
        with pytest.raises(ValueError):
            stage(j, "retry")


def _crash_after_stage(tmp_path, exitcode):
    import os

    with paper_journal(tmp_path / "paper.db", "paper") as j:
        j.reconcile(EMPTY)
        stage(j, "lost")
        os._exit(exitcode)


def test_working_parent_requires_protection_and_filled_parent_reserves_margin(tmp_path):
    path = tmp_path / "paper.db"
    with paper_journal(path, "paper") as j:
        j.reconcile(EMPTY)
        parent, stop, target, timed = stage(j, "pending")
        working = tuple(echo(x, "working") for x in (parent, stop, target, timed))
        broken = (working[0], echo(stop, "cancelled"), *working[2:])
        assert j.reconcile(replace(EMPTY, orders=broken)).problems
        delayed = (echo(parent, "filled"), *broken[1:])
        assert j.reconcile(replace(EMPTY, orders=delayed)).problems
        assert j.at_risk_contracts() == 1
    with paper_journal(path, "paper") as j:
        unsent = tuple(echo(x.leg, "unsent") for x in working)
        assert any("acknowledged" in p for p in j.reconcile(replace(EMPTY, orders=unsent)).problems)


def test_commissions_and_cash_transfer_at_daily_floor(tmp_path):
    from algua.futures.account import assess

    path = tmp_path / "paper.db"
    with paper_journal(path, "paper") as j:
        j.reconcile(EMPTY)
        parent, stop, target, timer = stage(j, "fee_boundary")
        snapshot = replace(
            EMPTY,
            orders=(
                echo(parent, "filled"),
                echo(stop, "filled"),
                echo(target, "cancelled"),
                echo(timer, "cancelled"),
            ),
            fills=(Fill("p", parent.ref, 24_000, 1), Fill("s", stop.ref, 23681, 2)),
            fees=(Fee("p", 62), Fee("s", 63)),
        )
        assert j.reconcile(snapshot).quiescent
        j.change_package("next")
    with paper_journal(path, "paper") as j:
        mark = AccountMark.from_fills(
            j,
            snapshot=snapshot,
            session=MARK.session,
            at=1001,
            opening_cash=MARK.equity,
            net_transfers=200_000,
            outside_costs=0,
            marks={},
        )
        result = assess(j, mark, replace(STRESS, proposed=0), now=1001, max_age=5)
        assert result.adjusted == 960_000 and result.observed == ("daily",)
        assert assess(j, mark, STRESS, now=1007, max_age=5).observed == ("daily",)


def test_interrupted_episode_releases_on_positive_no_fill_evidence(tmp_path):
    path = tmp_path / "paper.db"
    with paper_journal(path, "paper") as j:
        j.reconcile(EMPTY)
        legs = stage(j, "partial")
        assert [leg.transmit for leg in legs] == [False, False, False, True]
        assert [leg.oca_type for leg in legs] == [None, 1, 1, 1]
        assert not j.reconcile(replace(EMPTY, orders=(echo(legs[0], "staged"),))).quiescent
    with paper_journal(path, "paper") as j:
        resolved = (echo(legs[0], "cancelled"), *(echo(x, "unsent") for x in legs[1:]))
        snapshot = replace(EMPTY, orders=resolved)
        assert j.reconcile(snapshot).quiescent
        with pytest.raises(ValueError, match="already used"):
            stage(j, "partial")
        j.change_package("replacement")
        assert j.at_risk_contracts() == 0


def test_unexpected_working_identities_need_distinct_terminal_evidence(tmp_path):
    path = tmp_path / "paper.db"
    with paper_journal(path, "paper") as j:
        j.reconcile(EMPTY)
        legs = stage(j, "known")
        resolved = replace(EMPTY, orders=tuple(echo(x, "unsent") for x in legs))
        manual = echo(replace(legs[0], ref="manual"), "working")
        other = replace(manual, broker_id="second")
        assert j.reconcile(replace(resolved, orders=(*resolved.orders, manual, other))).problems
        assert not j.reconcile(resolved).quiescent
    with paper_journal(path, "paper") as j:
        assert not j.reconcile(resolved).quiescent
        cancelled = replace(manual, status="cancelled")
        wrong_contract = replace(other, leg=replace(other.leg, contract=456), status="cancelled")
        for remaining in ((), (replace(other, status="unsent"),), (wrong_contract,)):
            seen = replace(resolved, orders=(*resolved.orders, cancelled, *remaining))
            assert not j.reconcile(seen).quiescent
            with pytest.raises(ValueError):
                j.change_package("replacement")
        both = replace(
            resolved,
            orders=(
                *resolved.orders,
                cancelled,
                wrong_contract,
                replace(other, status="cancelled"),
            ),
        )
        assert j.reconcile(both).quiescent


def opened_episode(j):
    assert j.reconcile(EMPTY).quiescent
    p, s, target, timer = stage(j, "episode")
    return replace(
        EMPTY,
        positions={123: 1},
        orders=(echo(p, "filled"), *(echo(x, "working") for x in (s, target, timer))),
        fills=(Fill("entry", p.ref, 24000, 1),),
        fees=(Fee("entry", 61),),
    )


def test_orphan_forced_close_reserves_risk_until_terminal_after_restart(tmp_path):
    path = tmp_path / "paper.db"
    with paper_journal(path, "paper") as j:
        opened = opened_episode(j)
        assert not j.reconcile(opened).problems
        f = j.force_close("episode")
        p, s, target, timer = opened.orders
        flat = replace(
            opened,
            positions={},
            orders=(
                p,
                echo(s.leg, "filled"),
                echo(target.leg, "cancelled"),
                echo(timer.leg, "cancelled"),
            ),
            fills=(*opened.fills, Fill("exit", s.leg.ref, 23980, 2)),
            fees=(*opened.fees, Fee("exit", 62)),
        )
        orphan = replace(flat, orders=(*flat.orders, echo(f, "working")))
        assert "working orphaned exit episode" in j.reconcile(orphan).problems
        assert j.at_risk_contracts() == 1
    with paper_journal(path, "paper") as j:
        assert j.at_risk_contracts() == 1
        assert j.reconcile(flat).problems
        assert j.at_risk_contracts() == 1
        unverified = replace(flat, orders=(*flat.orders, Order(f, "cancelled", None)))
        assert j.reconcile(unverified).problems
        assert j.at_risk_contracts() == 1
        assert j.reconcile(replace(flat, orders=(*flat.orders, echo(f, "cancelled")))).quiescent
        assert j.at_risk_contracts() == 0


@pytest.mark.parametrize("fee_state", ["delayed", "omitted", "conflicting", "invalid_amount"])
def test_fee_only_problem_permits_one_verified_close(tmp_path, fee_state):
    path = tmp_path / "paper.db"
    with paper_journal(path, "paper") as j:
        opened = opened_episode(j)
        if fee_state != "delayed":
            assert not j.reconcile(opened).problems
        fees = (*opened.fees, Fee("entry", 80)) if fee_state == "conflicting" else ()
        if fee_state == "invalid_amount":
            fees = (Fee("entry", -5),)
        pending = replace(opened, fees=fees)
        recovery = j.reconcile(pending)
        assert j.last_recovery == recovery
        assert recovery.problems and not recovery.quiescent
        with pytest.raises(ValueError):
            j.change_package("replacement")
        close = j.force_close("episode")
        assert j.last_recovery is None
        assert close.group == opened.orders[1].leg.group
        with pytest.raises(ValueError):
            j.force_close("episode")
    with paper_journal(path, "paper") as j:
        assert j.last_recovery is None
        for snapshot in (
            pending,
            opened,
            replace(opened, orders=(*opened.orders, echo(close, "working"))),
        ):
            j.reconcile(snapshot)
            with pytest.raises(ValueError):
                j.force_close("episode")


@pytest.mark.parametrize(
    "fault", ["unmatched_fee", "missing_execution", "wrong_group", "pending_cancel", "incomplete"]
)
def test_fee_gap_cannot_mask_ambiguous_close_evidence(tmp_path, fault):
    with paper_journal(tmp_path / "paper.db", "paper") as j:
        opened = opened_episode(j)
        assert not j.reconcile(opened).problems
        snapshot = replace(opened, fees=())
        if fault == "unmatched_fee":
            snapshot = replace(snapshot, fees=(Fee("unknown", 50),))
        elif fault == "missing_execution":
            snapshot = replace(snapshot, fills=())
        elif fault == "incomplete":
            snapshot = replace(snapshot, complete=False)
        else:
            stop = snapshot.orders[1]
            suspect = (
                replace(stop, leg=replace(stop.leg, group="other"))
                if fault == "wrong_group"
                else replace(stop, status="pending_cancel")
            )
            snapshot = replace(snapshot, orders=(snapshot.orders[0], suspect, *snapshot.orders[2:]))
        assert j.reconcile(snapshot).problems
        with pytest.raises(ValueError):
            j.force_close("episode")


def test_unjournaled_prior_close_identity_prevents_another_close(tmp_path):
    with paper_journal(tmp_path / "paper.db", "paper") as j:
        opened = opened_episode(j)
        prior = replace(
            opened.orders[1].leg, ref="episode/F", role="F", parent=None, price_ticks=None
        )
        seen = replace(opened, orders=(*opened.orders, echo(prior, "cancelled")), fees=())
        for snapshot in (seen, opened):
            j.reconcile(snapshot)
            with pytest.raises(ValueError):
                j.force_close("episode")


def closed_episode(opened):
    p, s, target, timer = opened.orders
    return replace(
        EMPTY,
        orders=(
            p,
            echo(s.leg, "filled"),
            echo(target.leg, "cancelled"),
            echo(timer.leg, "cancelled"),
        ),
        fills=(*opened.fills, Fill("exit", s.leg.ref, 23980, 2)),
        fees=(*opened.fees, Fee("exit", 62)),
    )


@pytest.mark.parametrize("wrong_first", [False, True])
@pytest.mark.parametrize("split", [False, True])
def test_same_stop_identity_with_conflicting_terms_blocks_close(tmp_path, wrong_first, split):
    path = tmp_path / "paper.db"
    with paper_journal(path, "paper") as j:
        opened = opened_episode(j)
        parent, stop, target, timer = opened.orders
        wrong = echo(replace(stop.leg, group="other"), "cancelled")
        reports = (wrong, stop) if wrong_first else (stop, wrong)
        initial = reports[:1] if split else reports
        j.reconcile(replace(opened, orders=(parent, *initial, target, timer)))
    with paper_journal(path, "paper") as j:
        remaining = reports[1:] if split else reports[::-1]
        for orders in ((parent, *remaining, target, timer), opened.orders):
            assert j.reconcile(replace(opened, orders=orders)).problems
            with pytest.raises(ValueError):
                j.force_close("episode")
    with paper_journal(path, "paper") as j:
        assert j.reconcile(opened).problems
        with pytest.raises(ValueError):
            j.force_close("episode")


def test_unexplained_position_survives_flat_and_unrelated_history(tmp_path):
    path = tmp_path / "paper.db"
    with paper_journal(path, "paper") as j:
        assert j.reconcile(replace(EMPTY, positions={987: -1})).problems
    with paper_journal(path, "paper") as j:
        for snapshot in (EMPTY, replace(EMPTY, complete=False), EMPTY):
            assert "unexplained account position 987 (-1)" in j.reconcile(snapshot).problems
            with pytest.raises(ValueError):
                j.change_package("replacement")


@pytest.mark.parametrize(
    "contract,quantity,explained", [(123, 1, True), (321, 1, False), (123, -1, False)]
)
def test_position_gap_requires_correlated_execution_path(tmp_path, contract, quantity, explained):
    path = tmp_path / "paper.db"
    with paper_journal(path, "paper") as j:
        opened = opened_episode(j)
        assert j.reconcile(replace(EMPTY, positions={contract: quantity})).problems
    with paper_journal(path, "paper") as j:
        flat = closed_episode(opened)
        assert not j.reconcile(replace(flat, fills=(), fees=())).quiescent
        assert j.reconcile(flat).quiescent == explained
        if explained:
            j.change_package("replacement")
        else:
            with pytest.raises(ValueError):
                j.change_package("replacement")


@pytest.mark.parametrize("reported", ["working", "pending_cancel", "filled"])
def test_partial_routed_parent_cannot_be_retired_as_unsent(tmp_path, reported):
    path = tmp_path / "paper.db"
    with paper_journal(path, "paper") as j:
        j.reconcile(EMPTY)
        legs = stage(j, "partial")
        assert j.reconcile(replace(EMPTY, orders=(Order(legs[0], reported, None),))).problems
    unsent = replace(EMPTY, orders=tuple(echo(leg, "unsent") for leg in legs))
    for snapshot in (unsent, EMPTY, unsent):
        with paper_journal(path, "paper") as j:
            assert j.at_risk_contracts() == 1
            assert j.reconcile(snapshot).problems
            assert j.at_risk_contracts() == 1
            with pytest.raises(ValueError):
                j.change_package("replacement")


@pytest.mark.parametrize("broker_id", ["venue/episode/F", None])
def test_cancelled_late_join_reported_pending_restores_reverse_risk(tmp_path, broker_id):
    path = tmp_path / "paper.db"
    with paper_journal(path, "paper") as j:
        opened = opened_episode(j)
        j.reconcile(opened)
        close = j.force_close("episode")
        flat = closed_episode(opened)
        cancelled = replace(flat, orders=(*flat.orders, echo(close, "cancelled")))
        assert j.reconcile(cancelled).quiescent
        assert j.at_risk_contracts() == 0
    with paper_journal(path, "paper") as j:
        pending = replace(flat, orders=(*flat.orders, Order(close, "pending_cancel", broker_id)))
        assert j.reconcile(pending).problems
        assert j.at_risk_contracts() == 1
    with paper_journal(path, "paper") as j:
        assert j.at_risk_contracts() == 1
        for snapshot in (flat, cancelled):
            assert j.reconcile(snapshot).problems
            assert j.at_risk_contracts() == 1


def test_partial_routed_parent_resolves_with_identified_cancellation(tmp_path):
    path = tmp_path / "paper.db"
    with paper_journal(path, "paper") as j:
        j.reconcile(EMPTY)
        parent, *children = stage(j, "partial")
        unsent = tuple(echo(leg, "unsent") for leg in children)
        assert j.reconcile(
            replace(EMPTY, orders=(Order(parent, "working", None), *unsent))
        ).problems
    with paper_journal(path, "paper") as j:
        assert j.reconcile(replace(EMPTY, orders=(echo(parent, "cancelled"), *unsent))).quiescent
        assert j.at_risk_contracts() == 0


def test_old_round_trip_cannot_explain_new_position(tmp_path):
    path = tmp_path / "paper.db"
    with paper_journal(path, "paper") as j:
        opened = opened_episode(j)
        flat = closed_episode(opened)
        assert j.reconcile(flat).quiescent
        assert j.reconcile(replace(flat, positions={123: 1})).problems
    with paper_journal(path, "paper") as j:
        assert j.reconcile(flat).problems
        with pytest.raises(ValueError):
            j.change_package("replacement")
