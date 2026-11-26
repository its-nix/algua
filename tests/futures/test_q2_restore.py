"""Q2 offline recovery from a synthetic off-source copy. Disposable signatures only."""

import shutil
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from algua.futures.account import AccountMark, Stress, assess
from algua.futures.journal import Bracket, Order, Snapshot, paper_journal
from algua.futures.offline_packages import offline_package_session

EMPTY = Snapshot("DEMO-A", True, {}, (), (), ())
OPEN = AccountMark(date(2026, 11, 23), 1000, 2_000_000, 0, 0)
ENTRY = Stress(1, 2500, 1000, 125, 200_000)
PENDING = replace(ENTRY, proposed=0)


def stage(journal, episode, mark):
    return journal.stage(
        episode,
        123,
        1,
        mark,
        ENTRY,
        bracket=Bracket(24000, 23980, 24040, 1800, 1900),
        now=mark.at,
        max_age=5,
    )


def backup(journal, target):
    with closing(sqlite3.connect(target)) as destination:
        journal.db.backup(destination)


@pytest.mark.parametrize("vintage", ["current", "stale"])
def test_off_source_restore_preserves_intents_and_recovers_loss_history(
    tmp_path, vintage, ceremony
):
    vault = tmp_path / "backup"
    vault.mkdir()
    # The deposit is not profit. The recovery after the trough cannot lift any halt.
    peak = replace(OPEN, at=1001, equity=2_310_000, net_transfers=200_000, outside_costs=10_000)
    loss = replace(peak, at=1002, equity=2_150_000)
    rebound = replace(peak, at=1003, equity=2_230_000)
    with TemporaryDirectory(dir=tmp_path) as source:
        _, policy, sign, anchor = ceremony
        with offline_package_session(Path(source) / "desk.db", EMPTY.account, anchor) as (j, v):
            assert j.reconcile(EMPTY).quiescent
            data = v.issue(policy, expires_at=100)
            v.consume(data, sign(data), policy)
            assert j.reconcile(EMPTY).quiescent
            legs = stage(j, "interrupted", OPEN)
            backup(j, vault / "stale")
            for mark in (peak, loss):
                assess(j, mark, PENDING, now=mark.at, max_age=5)
            reference = assess(j, rebound, PENDING, now=rebound.at, max_age=5)
            assert reference.peak == 2_100_000
            assert reference.observed == ("daily", "peak", "pilot")
            backup(j, vault / "current")

    restored = tmp_path / "replacement"
    restored.mkdir()
    db = restored / "desk.db"
    shutil.copyfile(vault / vintage, db)
    with paper_journal(db, EMPTY.account) as j:
        assert j.db.execute("SELECT package FROM b2_receipts").fetchone() == (data,)
        assert j.last_recovery is None
        with pytest.raises(ValueError, match="cannot stage"):
            stage(j, "new", OPEN)
        with pytest.raises(ValueError, match="requires reconciled quiescence"):
            j.consume_quiescence()
        assert j.at_risk_contracts() == 1
        recovery = j.reconcile(EMPTY)
        assert set(recovery.problems) == {"unresolved leg " + leg.ref for leg in legs}
        assert not recovery.quiescent
        with pytest.raises(ValueError, match="cannot stage"):
            stage(j, "retry", OPEN)

        # Supply the missing trusted mark stream independently of the old backup.
        if vintage == "stale":
            for mark in (peak, loss):
                assess(j, mark, PENDING, now=rebound.at, max_age=5)
        assert assess(j, rebound, PENDING, now=rebound.at, max_age=5) == reference
        terminal = replace(EMPTY, orders=tuple(Order(leg, "unsent", None) for leg in legs))
        assert j.reconcile(terminal).quiescent
        assert j.at_risk_contracts() == 0
        with pytest.raises(ValueError, match="episode already used"):
            stage(j, "interrupted", rebound)
        with pytest.raises(ValueError, match="entry blocked: daily, peak, pilot"):
            stage(j, "new", rebound)


def test_second_journal_cannot_inherit_original_reconciliation(tmp_path, ceremony):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    _, policy, sign, anchor = ceremony
    with offline_package_session(first / "desk.db", EMPTY.account, anchor) as (original, v):
        assert original.reconcile(EMPTY).quiescent
        data = v.issue(policy, expires_at=100)
        v.consume(data, sign(data), policy)
        assert original.reconcile(EMPTY).quiescent
        backup(original, second / "desk.db")
        # Each installation has its own local file lock. Quiescence on the
        # still-running original must never be evidence for a cold clone.
        with paper_journal(second / "desk.db", EMPTY.account) as clone:
            assert clone.last_recovery is None
            with pytest.raises(ValueError, match="cannot stage"):
                stage(clone, "second-installation", OPEN)
            with pytest.raises(ValueError, match="requires reconciled quiescence"):
                clone.consume_quiescence()
            assert clone.at_risk_contracts() == 0
            incomplete = clone.reconcile(replace(EMPTY, complete=False))
            assert incomplete.problems == ("incomplete account history",)
            assert not incomplete.quiescent
            with pytest.raises(ValueError, match="cannot stage"):
                stage(clone, "after-incomplete-history", OPEN)
            with pytest.raises(ValueError, match="requires reconciled quiescence"):
                clone.consume_quiescence()
            assert clone.at_risk_contracts() == 0
