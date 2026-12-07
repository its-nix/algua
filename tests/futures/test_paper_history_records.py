import sqlite3
import subprocess
from contextlib import closing
from dataclasses import replace
from datetime import date

import pytest

from algua.futures.account import AccountMark, Stress, assess
from algua.futures.journal import paper_journal
from algua.futures.offline_desk import EntryBlocked
from algua.futures.paper_history_records import (
    EquityObservation,
    LedgerObservation,
    PaperHistoryRecords,
    signing_payload,
)
from algua.futures.paper_qualification import account_history

ACCOUNT = "DU123456"
DAY = date(2026, 3, 16)
MARK = EquityObservation(ACCOUNT, 1, DAY, 100, 2_000_000)
FLOW = LedgerObservation(ACCOUNT, 1, 100, 103, 0, 0)


@pytest.fixture
def sources(tmp_path):
    lines = []
    for role in ("equity", "ledger"):
        key = tmp_path / role
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True)
        lines.append(
            f'{role} namespaces="algua-paper-usd-v1-{role}" {key.with_suffix(".pub").read_text()}'
        )
    anchor = tmp_path / "sources"
    anchor.write_text("".join(lines))
    store = PaperHistoryRecords(tmp_path / "history.sqlite", anchor)

    def sign(row, key=None):
        role = "equity" if isinstance(row, EquityObservation) else "ledger"
        return subprocess.run(
            [
                "ssh-keygen",
                "-Y",
                "sign",
                "-n",
                f"algua-paper-usd-v1-{role}",
                "-f",
                tmp_path / (key or role),
            ],
            input=signing_payload(row).encode(),
            capture_output=True,
            check=True,
        ).stdout

    return store, sign


def test_durable_scoped_observations_do_not_qualify_adapter(sources):
    store, sign = sources
    peak = replace(MARK, sequence=2, at=106, equity=2_200_000)
    ledger = replace(FLOW, sequence=2, through=106, published_at=109, net_transfers=50_000)
    for row in (ledger, FLOW, MARK, peak, peak, replace(MARK, account="DU987654")):
        store.append(row, sign(row))
    reopened = PaperHistoryRecords(store.path, store.source_signers)
    assert reopened.replay(ACCOUNT, inception=100, through=106, now=110) == (
        AccountMark(DAY, 100, 2_000_000, 0, 0),
        AccountMark(DAY, 106, 2_200_000, 50_000, 0),
    )
    with pytest.raises(EntryBlocked):
        reopened.replay("DU987654", inception=100, through=100, now=110)
    with pytest.raises(EntryBlocked):
        reopened.replay(ACCOUNT, inception=100, through=106, now=108)
    with pytest.raises(EntryBlocked):
        account_history(ACCOUNT)


@pytest.mark.parametrize(
    "rows",
    [
        (),
        (MARK,),
        (FLOW,),
        (MARK, replace(FLOW, through=99)),
        (MARK, replace(FLOW, published_at=99)),
        (MARK, replace(FLOW, outside_costs=-1)),
        (MARK, FLOW, replace(MARK, sequence=3, at=108)),
    ],
)
def test_incomplete_or_ambiguous_records_block(sources, rows):
    store, sign = sources
    for row in rows:
        store.append(row, sign(row))
    with pytest.raises(EntryBlocked):
        store.replay(ACCOUNT, inception=100, through=100, now=110)


def test_authenticated_conflict_persists_after_retry(sources):
    store, sign = sources
    store.append(MARK, sign(MARK))
    store.append(FLOW, sign(FLOW))
    for row in (replace(MARK, equity=1), MARK):
        with pytest.raises(EntryBlocked, match="conflicting"):
            store.append(row, sign(row))
    with pytest.raises(EntryBlocked, match="conflicting"):
        PaperHistoryRecords(store.path, store.source_signers).replay(
            ACCOUNT, inception=100, through=100, now=110
        )


def test_source_roles_payload_and_persisted_signature_verified(sources):
    store, sign = sources
    with pytest.raises(EntryBlocked, match="unverified"):
        store.append(MARK, sign(MARK, key="ledger"))
    with pytest.raises(EntryBlocked, match="unverified"):
        store.append(replace(MARK, account="DU7"), sign(MARK))
    store.append(MARK, sign(MARK))
    store.append(FLOW, sign(FLOW))
    with pytest.raises(EntryBlocked, match="boundary"):
        store.replay(ACCOUNT, inception=100, through=105, now=110)
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute(
            "UPDATE observations SET payload=? WHERE role='equity'",
            (signing_payload(replace(MARK, equity=1)),),
        )
    with pytest.raises(EntryBlocked, match="unverified"):
        store.replay(ACCOUNT, inception=100, through=100, now=110)


def test_loss_path_replays_after_restart_and_missing_segment_blocks(sources):
    store, sign = sources
    for seq, equity in enumerate((2_000_000, 2_200_000, 1_900_000, 2_020_000), start=1):
        stamp = 100 + seq
        for row in (
            replace(MARK, sequence=seq, at=stamp, equity=equity),
            replace(FLOW, sequence=seq, through=stamp, published_at=stamp + 2),
        ):
            store.append(row, sign(row))
    reopened = PaperHistoryRecords(store.path, store.source_signers)
    marks = reopened.replay(ACCOUNT, inception=101, through=104, now=106)
    with paper_journal(store.path.with_name("fresh-desk.sqlite"), ACCOUNT) as desk:
        for mark in marks:
            result = assess(desk, mark, Stress(0, 0, 0, 0, 0), now=106, max_age=60)
        assert result.peak == 2_200_000
        assert result.observed == ("daily", "peak", "pilot")
    for seq in (2, 3, 4):
        with closing(sqlite3.connect(store.path)) as db, db:
            saved = db.execute("SELECT * FROM observations WHERE seq=?", (seq,)).fetchall()
            db.execute("DELETE FROM observations WHERE seq=?", (seq,))
        with pytest.raises(EntryBlocked):
            reopened.replay(ACCOUNT, inception=101, through=104, now=106)
        with closing(sqlite3.connect(store.path)) as db, db:
            db.executemany("INSERT INTO observations VALUES (?,?,?,?,?)", saved)
