"""Paper decision consumption across disconnected CLI invocations."""

import errno
import json
import multiprocessing
import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner

from algua.cli.main import app
from algua.futures import ibkr_paper, paper_qualification
from tests.futures.test_ibkr_paper import NOW, fake_desk
from tests.futures.test_ibkr_paper import desk as desk
from tests.futures.test_paper_entry_admission import installed_history


def test_refused_primary_cannot_be_replaced_until_next_minute(desk, monkeypatch):
    broker, invoke, submit = desk
    with monkeypatch.context() as patch:
        patch.setattr(paper_qualification, "account_history", installed_history)
        invoke(*submit, error="account_history")
    assert not broker.sent

    path = Path(submit[-1])
    original = json.loads(path.read_text())
    _replace_winner(path)
    broker.expected_action = "SELL"
    invoke(*submit, error="replayed_bar")
    assert not broker.sent
    with closing(sqlite3.connect(broker.db.with_suffix(".decisions.sqlite"))) as db:
        (saved,) = db.execute("SELECT batch FROM decisions").fetchone()
        assert json.loads(saved)["replies"] == original["replies"]

    later = NOW + timedelta(minutes=1)
    monkeypatch.setattr(ibkr_paper, "_now", lambda: later)
    path.write_text(
        path.read_text().replace(original["bar_end"], later.replace(second=0).isoformat())
    )
    invoke(*submit, error="staging_unqualified")
    assert [(order.action, order.transmit) for order in broker.sent] == [
        ("SELL", False),
        ("BUY", False),
        ("BUY", False),
    ]


def _replace_winner(path):
    batch = json.loads(path.read_text())
    primary = json.loads(batch["replies"]["primary"])
    batch["replies"]["primary"] = json.dumps(
        {k: primary[k] for k in ("version", "episode", "contract")} | {"side": "flat"}
    )
    path.write_text(json.dumps(batch))


def _hold_first_decision(directory, entered, release):
    with pytest.MonkeyPatch.context() as patch:
        _, invoke, submit = fake_desk(directory, patch)

        def wait_in_history(account):
            entered.set()
            release.wait(60)
            return installed_history(account)

        patch.setattr(paper_qualification, "account_history", wait_in_history)
        invoke(*submit, error="account_history")


def test_racing_retry_and_owner_death(desk, tmp_path):
    broker, invoke, submit = desk
    context = multiprocessing.get_context("spawn")
    entered, release = context.Event(), context.Event()
    owner = context.Process(target=_hold_first_decision, args=(tmp_path, entered, release))
    owner.start()
    try:
        assert entered.wait(45)
        _replace_winner(Path(submit[-1]))
        broker.expected_action = "SELL"
        result = CliRunner().invoke(app, ["futures", "ibkr-paper", *submit])
        failure = json.loads(result.stdout)
        assert result.exit_code == 1 and failure["ok"] is False
        assert f"[Errno {errno.EWOULDBLOCK}]" in failure["error"]
        assert not broker.sent
    finally:
        owner.terminate()
        owner.join(10)
    assert owner.exitcode is not None
    invoke(*submit, error="replayed_bar")
    assert not broker.sent


def test_failed_decision_write_precedes_selection_and_preserves_prior_bar(desk, monkeypatch):
    broker, invoke, submit = desk
    with monkeypatch.context() as patch:
        patch.setattr(paper_qualification, "account_history", installed_history)
        invoke(*submit, error="account_history")
    path = Path(submit[-1])
    original = path.read_text()
    end = json.loads(original)["bar_end"]
    later = NOW + timedelta(minutes=1)
    path.write_text(original.replace(end, later.replace(second=0).isoformat()))
    with closing(sqlite3.connect(broker.db.with_suffix(".decisions.sqlite"))) as db:
        before = db.execute("SELECT * FROM decisions").fetchall()
        db.execute("""CREATE TRIGGER interrupt AFTER INSERT ON decisions
                      BEGIN SELECT RAISE(ABORT, 'interrupted'); END""")
        with monkeypatch.context() as patch:
            patch.setattr(ibkr_paper, "_now", lambda: later)
            patch.setattr(ibkr_paper, "select_proposal", lambda *args: pytest.fail("selected"))
            invoke(*submit, error="decision_store")
        assert db.execute("SELECT * FROM decisions").fetchall() == before
    path.write_text(original)
    invoke(*submit, error="replayed_bar")
    assert not broker.sent


def test_preexisting_journal_cursor_still_consumes_bar(desk):
    broker, invoke, submit = desk
    invoke()
    with closing(sqlite3.connect(broker.db)) as db, db:
        db.execute("CREATE TABLE b5_cursor (id INTEGER PRIMARY KEY, bar INT)")
        db.execute("INSERT INTO b5_cursor VALUES (1, ?)", (int(NOW.replace(second=0).timestamp()),))
    invoke(*submit, error="replayed_bar")
    assert not broker.sent
