"""Paper entry qualification through the CLI, using the disconnected session fixture."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from typer.testing import CliRunner

from algua.cli.main import app
from algua.futures import paper_qualification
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
