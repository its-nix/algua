"""Signed changes in a disposable synthetic B4/B5 journal."""

import hashlib
import os
import sqlite3
import time
from contextlib import closing
from dataclasses import replace
from datetime import date
from multiprocessing import get_context

import pytest

from algua.futures.account import AccountMark, Stress
from algua.futures.journal import Bracket, Fee, Fill, Order, Snapshot, paper_journal
from algua.futures.offline_desk import ACCOUNT
from algua.futures.offline_packages import offline_package_session

EMPTY = Snapshot(ACCOUNT, True, {}, (), (), ())


def stage(journal):
    return journal.stage(
        "test",
        123,
        1,
        AccountMark(date(2026, 11, 23), 1000, 2_000_000, 0, 0),
        Stress(1, 2500, 1000, 125, 200_000),
        bracket=Bracket(24000, 23980, 24040, 1800, 1900),
        now=1000,
        max_age=5,
    )


def receipts(journal):
    return journal.db.execute("SELECT digest, package FROM b2_receipts ORDER BY rowid").fetchall()


def test_signed_change_requires_account_and_terminal_intents(tmp_path, ceremony):
    _, policy, sign, anchor = ceremony
    with offline_package_session(tmp_path / "desk", ACCOUNT, anchor) as (journal, verifier):
        data = verifier.issue(policy, expires_at=100)
        journal.reconcile(EMPTY)
        with pytest.raises(ValueError, match="wrong journal account"):
            verifier.consume(data, sign(data), policy)
        policy = policy | {"account": ACCOUNT}
        data = verifier.issue(policy, expires_at=100)
        sig = sign(data)
        with pytest.raises(ValueError, match="signature"):
            verifier.consume(data, sign(data + b" "), policy)
        assert not receipts(journal)
        legs = stage(journal)
        with journal.db:
            journal.db.execute("UPDATE desk SET package='staged order terms'")
        for snapshot in (EMPTY, replace(EMPTY, account="other"), replace(EMPTY, complete=False)):
            assert not journal.reconcile(snapshot).quiescent
            with pytest.raises(ValueError, match="quiescence"):
                verifier.consume(data, sig, policy)
        assert not receipts(journal)
        terminal = replace(EMPTY, orders=tuple(Order(leg, "unsent", None) for leg in legs))
        assert journal.reconcile(terminal).quiescent
        verifier.consume(data, sig, policy)
        assert journal.last_recovery is None
        assert journal.db.execute("SELECT package FROM desk").fetchone() == ("staged order terms",)
        assert receipts(journal) == [(hashlib.sha256(data).hexdigest(), data)]
        journal.reconcile(terminal)
        with pytest.raises(ValueError, match="pending"):
            verifier.consume(data, sig, policy)


@pytest.mark.parametrize("filled", [False, True], ids=["working-parent", "open-position"])
def test_reconciled_busy_desk_refuses_signed_change(tmp_path, ceremony, filled):
    _, policy, sign, anchor = ceremony
    policy = policy | {"account": ACCOUNT}
    with offline_package_session(tmp_path / "desk", ACCOUNT, anchor) as (journal, verifier):
        data = verifier.issue(policy, expires_at=100)
        journal.reconcile(EMPTY)
        parent, *children = stage(journal)
        working = tuple(Order(leg, "working", leg.ref) for leg in children)
        snapshot = replace(
            EMPTY,
            positions={123: 1} if filled else {},
            orders=(Order(parent, "filled" if filled else "working", parent.ref), *working),
            fills=(Fill("entry", parent.ref, 24000, 1),) if filled else (),
            fees=(Fee("entry", 0),) if filled else (),
        )
        recovery = journal.reconcile(snapshot)
        assert not recovery.problems and not recovery.quiescent
        with pytest.raises(ValueError, match="quiescence"):
            verifier.consume(data, sign(data), policy)
        assert not receipts(journal)


def test_failed_write_retries_and_durable_nonce_refuses_reissue(tmp_path, ceremony, monkeypatch):
    _, policy, sign, anchor = ceremony
    monkeypatch.setattr("algua.futures.desk_signing.secrets.token_hex", lambda size: "ab" * size)
    with offline_package_session(tmp_path / "desk", policy["account"], anchor) as (journal, v):
        empty = replace(EMPTY, account=journal.account)
        data = v.issue(policy, expires_at=100)
        sig = sign(data)
        journal.reconcile(empty)
        journal.db.execute(
            "CREATE TEMP TRIGGER fail BEFORE INSERT ON b2_receipts "
            "BEGIN SELECT RAISE(ABORT,'injected failure'); END"
        )
        with pytest.raises(sqlite3.IntegrityError, match="injected failure"):
            v.consume(data, sig, policy)
        assert not receipts(journal)
        journal.db.execute("DROP TRIGGER fail")
        journal.reconcile(empty)
        v.consume(data, sig, policy)
        again = v.issue(policy, expires_at=101)
        journal.reconcile(empty)
        with pytest.raises(ValueError, match="nonce already consumed"):
            v.consume(again, sign(again), policy)
        assert receipts(journal) == [(hashlib.sha256(data).hexdigest(), data)]


def crash_consumer(path, anchor, policy, pipe, during_commit):
    with offline_package_session(path, policy["account"], anchor) as (journal, v):
        data = v.issue(policy, expires_at=int(time.time()) + 120)
        pipe.send(data)
        signature = pipe.recv()
        journal.reconcile(replace(EMPTY, account=journal.account))
        if during_commit:

            def before_commit(sql):
                if sql == "COMMIT":
                    os._exit(31)

            journal.db.set_trace_callback(before_commit)
        v.consume(data, signature, policy)
        os._exit(32)


@pytest.mark.parametrize("during_commit", [True, False])
def test_crash_and_restore_never_rearm(tmp_path, ceremony, during_commit):
    _, policy, sign, anchor = ceremony
    path = tmp_path / "original"
    restored = tmp_path / "restored"
    ctx = get_context("spawn")
    parent, child = ctx.Pipe()
    with parent, child:
        process = ctx.Process(
            target=crash_consumer, args=(path, anchor, policy, child, during_commit)
        )
        process.start()
        try:
            assert parent.poll(10)
            data = parent.recv()
            signature = sign(data)
            parent.send(signature)
            process.join(10)
            assert process.exitcode == (31 if during_commit else 32)
        finally:
            if process.is_alive():
                process.kill()
                process.join()
    expected = [] if during_commit else [(hashlib.sha256(data).hexdigest(), data)]
    with (
        paper_journal(path, policy["account"]) as journal,
        closing(sqlite3.connect(restored)) as db,
    ):
        assert receipts(journal) == expected
        journal.db.backup(db)
    for copy in (path, restored):
        with paper_journal(copy, policy["account"]) as journal:
            assert journal.reconcile(replace(EMPTY, account=journal.account)).quiescent
            assert receipts(journal) == expected
        with (
            pytest.raises(FileExistsError),
            offline_package_session(copy, policy["account"], anchor),
        ):
            pytest.fail("unfenced journal opened a new ceremony")
    with offline_package_session(tmp_path / "second", policy["account"], anchor) as (journal, v):
        journal.reconcile(replace(EMPTY, account=journal.account))
        with pytest.raises(ValueError, match="pending"):
            v.consume(data, signature, policy)
        assert not receipts(journal)
