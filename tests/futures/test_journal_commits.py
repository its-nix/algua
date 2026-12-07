"""Shared journal evidence operations keep their distinct conflict semantics."""

import sqlite3
from contextlib import closing

import pytest

from algua.futures._journal_evidence import acknowledge
from algua.futures.journal import paper_journal
from algua.futures.journal_commits import (
    acknowledgements,
    commit_acknowledgement,
    commit_disputes,
    commit_incident,
)


def test_acknowledgement_conflicts(tmp_path):
    with paper_journal(tmp_path / "j.sqlite", "DU1") as journal:
        commit_acknowledgement(journal, "e/P", "11")
        # Staging binds only new legs: a repeated ref or a reused broker ID is an error.
        for ref, broker_id in (("e/P", "11"), ("e/P", "12"), ("e/S", "11")):
            with pytest.raises(sqlite3.IntegrityError):
                commit_acknowledgement(journal, ref, broker_id)
        # Readback evidence keeps the first binding and reports any disagreement.
        assert acknowledge(journal.db, "e/P", "11")
        assert not acknowledge(journal.db, "e/P", "12")
        assert not acknowledge(journal.db, "e/S", "11")
        assert acknowledge(journal.db, "e/L", "13")
        journal.db.rollback()
        assert acknowledgements(journal.db) == {"e/P": "11"}


def test_adapter_evidence_is_committed_and_idempotent(tmp_path):
    path = tmp_path / "j.sqlite"
    with paper_journal(path, "DU1") as journal:
        commit_incident(journal, "ambiguous staging e: x")
        commit_incident(journal, "ambiguous staging e: x")
        commit_disputes(journal, {("e/P", "terms"), ("e/P", "terms"), ("e/S", "terms")})
        commit_disputes(journal, set())
        # Visible to an independent connection before the journal closes.
        with closing(sqlite3.connect(path)) as other:
            assert other.execute("SELECT reason FROM incidents").fetchall() == [
                ("ambiguous staging e: x",)
            ]
            assert sorted(other.execute("SELECT * FROM disputed")) == [
                ("e/P", "terms"),
                ("e/S", "terms"),
            ]
