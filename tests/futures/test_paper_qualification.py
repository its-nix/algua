from dataclasses import replace
from datetime import date
from types import SimpleNamespace as NS

import pytest

from algua.futures.account import AccountMark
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
    dip = replace(MARK, at=110, equity=2_010_000, net_transfers=48_000, outside_costs=2_000)
    last = replace(LAST, equity=2_060_000, net_transfers=48_000, outside_costs=2_000)
    history = replace(HISTORY, marks=(MARK, dip, last), mark_count=3)
    path = tmp_path / "paper.db"
    for _ in range(2):
        with paper_journal(path, ACCOUNT) as journal:
            assert qualify_history(journal, history, DAY, 120, opens_at=100) == last
            assert journal.db.execute("SELECT opening,peak,daily FROM risk").fetchone() == (
                2_000_000,
                2_010_000,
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
