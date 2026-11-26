"""Paper entry qualification through the CLI, using the disconnected session fixture."""

import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from typer.testing import CliRunner

from algua.cli.main import app
from algua.futures import paper_qualification
from algua.futures.journal import paper_journal
from tests.futures.test_ibkr_paper import ACCOUNT
from tests.futures.test_ibkr_paper import desk as desk

# Capture the installed provider before the fake session fixture supplies its tape.
installed_history = paper_qualification.account_history


def test_margin_exceeding_stressed_collateral_blocks_entry(desk):
    broker, invoke, submit = desk
    broker.whatIfOrder = lambda *args: NS(
        warningText="",
        initMarginAfter="18000",
        maintMarginAfter="12000",
        equityWithLoanAfter="20000",
    )
    invoke(*submit, error="stage_blocked")
    with closing(sqlite3.connect(broker.db)) as check:
        assert check.execute("SELECT count(*) FROM legs").fetchone() == (0,)
    assert not broker.sent


def test_proposal_cannot_supply_accounting(desk):
    broker, _, submit = desk
    path = Path(submit[-1])
    batch = json.loads(path.read_text())
    for key in ("net_transfers_cents", "outside_costs_cents"):
        path.write_text(json.dumps(batch | {key: 0}))
        result = CliRunner().invoke(app, ["futures", "ibkr-paper", *submit])
        assert result.exit_code == 1 and json.loads(result.stdout)["ok"] is False
    assert not broker.sent


def test_missing_recorder_blocks_before_preview_or_intent(desk, monkeypatch):
    broker, invoke, submit = desk
    monkeypatch.setattr(paper_qualification, "account_history", installed_history)
    broker.whatIfOrder = lambda *args: pytest.fail("unexpected margin preview")
    invoke(*submit, error="account_history")
    with closing(sqlite3.connect(broker.db)) as check:
        assert check.execute("SELECT count(*) FROM legs").fetchone() == (0,)
    assert not broker.sent


@pytest.mark.parametrize("lower_peak", [False, True])
def test_verified_intraday_peak_blocks_stressed_entry_after_restart(desk, monkeypatch, lower_peak):
    broker, invoke, submit = desk
    invoke()
    history = paper_qualification.account_history(ACCOUNT)
    opening, last = history.marks
    high = replace(opening, equity=2_147_000, at=opening.at + 1)
    history = replace(history, marks=(opening, high, last), mark_count=3)
    monkeypatch.setattr(paper_qualification, "account_history", lambda account: history)

    # Twenty MES ticks plus gap and fees puts $19,963.80 below the $19,970 peak floor.
    path = Path(submit[-1])
    batch = json.loads(path.read_text())
    primary = json.loads(batch["replies"]["primary"])
    primary["stop_ticks"] = primary["entry_ticks"] - 20
    batch["replies"]["primary"] = json.dumps(primary)
    path.write_text(json.dumps(batch))

    with paper_journal(broker.db, ACCOUNT) as journal:
        paper_qualification.qualify_history(
            journal, history, last.session, last.at, opens_at=opening.at
        )
        if lower_peak:
            with journal.db:
                journal.db.execute("UPDATE risk SET peak=2000000")
            before = list(journal.db.iterdump())
            broker.whatIfOrder = lambda *args: pytest.fail("unexpected margin preview")

    before_bytes = broker.db.read_bytes() if lower_peak else None
    result = invoke(*submit, error="account_history" if lower_peak else "stage_blocked")
    if lower_peak:
        invoke(*submit, error="replayed_bar")
        assert broker.db.read_bytes() == before_bytes
    with closing(sqlite3.connect(broker.db)) as db:
        assert db.execute("SELECT count(*) FROM legs").fetchone() == (0,)
        if lower_peak:
            assert list(db.iterdump()) == before
        else:
            assert "peak" in str(result)
    assert not broker.sent
