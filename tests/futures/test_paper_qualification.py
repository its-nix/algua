import sqlite3
from dataclasses import replace
from datetime import date
from types import SimpleNamespace as NS

import pytest

from algua.futures.account import AccountMark, Stress, assess
from algua.futures.journal import paper_journal
from algua.futures.offline_desk import EntryBlocked
from algua.futures.paper_qualification import (
    AccountHistory,
    account_history,
    preview_margin,
    qualify_history,
)

DAY = date(2026, 3, 16)
ACCOUNT = "DU123456"
MARK = AccountMark(DAY, 100, 2_000_000, 0, 0)
LAST = replace(MARK, at=115)
HISTORY = AccountHistory(ACCOUNT, "USD", 100, 115, 115, 2, ((DAY, 100),), (MARK, LAST))


def test_default_trusted_recorder_is_unavailable():
    with pytest.raises(EntryBlocked, match="unavailable"):
        account_history(ACCOUNT)


@pytest.mark.parametrize(
    "changes",
    [
        {"account": "DU9"},
        {"base_currency": "EUR"},
        {"marks": ()},
        {"inception_at": 99},
        {"session_openings": ((DAY, 99),)},
        {"marks": (LAST,)},
        {"marks_through": None},
        {"flows_through": None},
        {"flows_through": 114},
        {"marks_through": 114},
        {"mark_count": 3},
        {"marks": (MARK, MARK, LAST), "mark_count": 3},
    ],
)
def test_gaps_and_unverified_evidence_block(tmp_path, changes):
    with paper_journal(tmp_path / "paper.db", ACCOUNT) as journal:
        with pytest.raises(EntryBlocked):
            qualify_history(journal, replace(HISTORY, **changes), DAY, 120, opens_at=100)


@pytest.mark.parametrize("now", [114, 176])
def test_future_or_stale_source_time_blocks(tmp_path, now):
    with paper_journal(tmp_path / "paper.db", ACCOUNT) as journal:
        with pytest.raises(EntryBlocked):
            qualify_history(journal, HISTORY, DAY, now, opens_at=100)


def test_replay_preserves_adjusted_peak_latch_and_refuses_rewritten_history(tmp_path):
    # A deposit conceals an intraday trading loss in raw NLV. Recovery of the
    # balance by entry time must not clear the observed daily breach.
    dip = replace(MARK, at=110, equity=2_008_000, net_transfers=48_000, outside_costs=2_000)
    last = replace(LAST, equity=2_060_000, net_transfers=48_000, outside_costs=2_000)
    history = replace(HISTORY, marks=(MARK, dip, last), mark_count=3)
    path = tmp_path / "paper.db"
    for _ in range(2):
        with paper_journal(path, ACCOUNT) as journal:
            assert qualify_history(journal, history, DAY, 120, opens_at=100) == last
            assert journal.db.execute("SELECT opening,peak,daily FROM risk").fetchone() == (
                2_000_000,
                2_012_000,
                1,
            )
    with paper_journal(path, ACCOUNT) as journal:
        with pytest.raises(EntryBlocked):
            qualify_history(
                journal, replace(history, marks=(MARK, last), mark_count=2), DAY, 120, opens_at=100
            )


def preview(**changes):
    fields = dict(
        warningText="",
        initMarginAfter="2999.50",
        maintMarginAfter="3100",
        equityWithLoanAfter="19000",
    )
    ib = NS(whatIfOrder=lambda contract, order: NS(**(fields | changes)))
    return preview_margin(ib, object(), object(), MARK)


def test_account_wide_post_trade_margin_and_eligible_collateral():
    assert preview() == 410_000


@pytest.mark.parametrize(
    "changes",
    [
        {"initMarginAfter": ""},
        {"initMarginAfter": "0"},
        {"maintMarginAfter": "-1"},
        {"equityWithLoanAfter": "1.7976931348623157E308"},
        {"initMarginAfter": "NaN"},
        {"initMarginAfter": "3100.001"},
        {"warningText": "margin estimate uncertain"},
    ],
)
def test_unusable_margin_blocks(changes):
    with pytest.raises(EntryBlocked):
        preview(**changes)


@pytest.mark.parametrize(
    "damage",
    [
        "ALTER TABLE risk DROP COLUMN basis",
        "UPDATE risk SET basis='unknown'",
        "UPDATE risk SET daily=NULL",
        "DELETE FROM risk",
        "DROP TABLE risk",
    ],
)
def test_untrusted_checkpoint_blocks_assessment_and_history_resume(tmp_path, damage):
    path = tmp_path / "paper.db"
    last = replace(LAST, equity=MARK.equity - 150_000, outside_costs=750)
    history = replace(HISTORY, marks=(MARK, last))
    with paper_journal(path, ACCOUNT) as journal:
        qualify_history(journal, history, DAY, 120, opens_at=100)
        assert journal.db.execute("SELECT daily, drawdown, pilot FROM risk").fetchone() == (1, 1, 1)
        with journal.db:
            journal.db.execute(damage)

    with paper_journal(path, ACCOUNT) as journal:
        before = list(journal.db.iterdump())
        with pytest.raises(EntryBlocked, match="authoritative account history"):
            qualify_history(journal, history, DAY, 120, opens_at=100)
        with pytest.raises(ValueError, match="authoritative account history"):
            assess(journal, replace(MARK, at=120), Stress(0, 0, 0, 0, 0), now=120, max_age=0)
        assert list(journal.db.iterdump()) == before


def test_first_history_pin_and_inception_mark_survive_or_rollback_together(tmp_path):
    path = tmp_path / "paper.db"
    with paper_journal(path, ACCOUNT) as journal:
        journal.db.executescript("""
            CREATE TABLE paper_history (id INTEGER PRIMARY KEY, stamp INT, digest TEXT);
            CREATE TRIGGER interrupt_pin BEFORE INSERT ON paper_history
            BEGIN SELECT RAISE(ABORT, 'interrupted'); END;
        """)
        with pytest.raises(sqlite3.IntegrityError, match="interrupted"):
            qualify_history(journal, HISTORY, DAY, 120, opens_at=100)
    with paper_journal(path, ACCOUNT) as journal:
        assert not journal.db.execute("PRAGMA table_info(risk)").fetchall()
        assert not journal.db.execute("SELECT * FROM paper_history").fetchall()
        journal.db.execute("DROP TRIGGER interrupt_pin")
        assert qualify_history(journal, HISTORY, DAY, 120, opens_at=100) == LAST


@pytest.mark.parametrize(
    "damage",
    [
        "inception=inception-1",
        "pilot_start=pilot_start-1",
        "opening=opening-1",
        "peak=peak-1",
        "daily=0",
        "drawdown=0",
        "pilot=0",
        "incubation=0",
    ],
)
def test_checkpoint_must_match_all_observed_anchors_and_latches(tmp_path, damage):
    high = replace(MARK, at=102, equity=2_250_000, net_transfers=50_000)
    trough = replace(high, at=104, equity=1_950_000, outside_costs=1_400_000)
    rebound = replace(trough, at=110, equity=2_050_000)
    marks = (MARK, high, trough, rebound)
    history = replace(HISTORY, marks=marks, mark_count=4, marks_through=110, flows_through=110)
    path = tmp_path / "paper.db"
    with paper_journal(path, ACCOUNT) as journal:
        qualify_history(journal, history, DAY, 120, opens_at=100)
        assert journal.db.execute(
            "SELECT daily,drawdown,pilot,incubation FROM risk"
        ).fetchone() == (1, 1, 1, 1)
        with journal.db:
            journal.db.execute(f"UPDATE risk SET {damage}")

    extended = replace(
        history,
        marks=(*marks, replace(rebound, at=115)),
        mark_count=5,
        marks_through=115,
        flows_through=115,
    )
    with paper_journal(path, ACCOUNT) as journal:
        before = list(journal.db.iterdump())
        with pytest.raises(EntryBlocked, match="differs from verified account history"):
            qualify_history(journal, extended, DAY, 120, opens_at=100)
        assert list(journal.db.iterdump()) == before


def test_restart_from_partial_replay_verifies_only_through_saved_mark(tmp_path):
    tomorrow = date(2026, 3, 17)
    dip = replace(MARK, at=105, equity=1_940_000)
    recovery = replace(MARK, session=tomorrow, at=115, equity=2_020_000)
    history = replace(
        HISTORY,
        marks=(MARK, dip, recovery),
        mark_count=3,
        session_openings=((DAY, 100), (tomorrow, 115)),
    )
    path = tmp_path / "paper.db"
    with paper_journal(path, ACCOUNT) as journal:
        # A temporary trigger disappears on reopen, as a process interruption would.
        qualify_history(
            journal,
            replace(HISTORY, marks=(MARK,), mark_count=1, marks_through=100, flows_through=100),
            DAY,
            100,
            opens_at=100,
        )
        journal.db.execute("""CREATE TEMP TRIGGER interrupt BEFORE INSERT ON risk
            WHEN NEW.stamp=115 BEGIN SELECT RAISE(ABORT, 'interrupted'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="interrupted"):
            qualify_history(journal, history, tomorrow, 120, opens_at=115)
        assert journal.db.execute("SELECT stamp FROM paper_history").fetchone() == (115,)
        assert journal.db.execute("SELECT stamp,daily,pilot FROM risk").fetchone() == (105, 1, 1)

    with paper_journal(path, ACCOUNT) as journal:
        assert qualify_history(journal, history, tomorrow, 120, opens_at=115) == recovery
        assert journal.db.execute("SELECT opening,peak,daily,pilot FROM risk").fetchone() == (
            2_020_000,
            2_020_000,
            0,
            1,
        )


def test_unexplained_saved_halt_is_refused_and_preserved(tmp_path):
    with paper_journal(tmp_path / "paper.db", ACCOUNT) as journal:
        qualify_history(journal, HISTORY, DAY, 120, opens_at=100)
        with journal.db:
            journal.db.execute("UPDATE risk SET pilot=1")
        before = list(journal.db.iterdump())
        with pytest.raises(EntryBlocked, match="differs from verified account history"):
            qualify_history(journal, HISTORY, DAY, 120, opens_at=100)
        assert list(journal.db.iterdump()) == before
