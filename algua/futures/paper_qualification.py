"""Entry-only account evidence for the attended, quiescent one-MES paper desk."""

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from algua.futures.account import (
    AccountMark,
    RiskCheckpoint,
    Stress,
    advance_checkpoint,
    assess,
    risk_checkpoint,
)
from algua.futures.journal import Journal
from algua.futures.offline_desk import MAX_MARK_AGE, EntryBlocked


@dataclass(frozen=True)
class AccountHistory:
    """Trusted producer contract, independent of the proposal and broker order stream.

    Supply every account mark from pilot inception, including each exchange session
    opening. Watermarks certify uninterrupted mark coverage and reconciled cumulative
    transfers AND costs paid outside the account through the last observation. None
    means unknown. Times are source times, never the time a cache was read.
    """

    account: str
    base_currency: str
    inception_at: int
    marks_through: int | None
    flows_through: int | None
    mark_count: int
    session_openings: tuple[tuple[date, int], ...]
    marks: tuple[AccountMark, ...]


def account_history(account: str) -> AccountHistory:
    # paper_history_records authenticates observations offline. It cannot supply the
    # independent opening schedule, interruption evidence or terminal watermarks.
    raise EntryBlocked("account_history", "trusted marks and cash-flow history unavailable")


def qualify_history(
    journal: Journal,
    history: AccountHistory,
    session: date,
    now: int,
    *,
    opens_at: int,
    on_verified: Callable[[], None] | None = None,
) -> AccountMark:
    marks = history.marks
    if (
        history.account != journal.account
        or history.base_currency != "USD"
        or not marks
        or history.mark_count != len(marks)
        or history.inception_at != marks[0].at
        or history.marks_through != marks[-1].at
        or history.flows_through != marks[-1].at
        or history.session_openings[-1:] != ((session, opens_at),)
        or marks[-1].session != session
        or not 0 <= now - marks[-1].at <= MAX_MARK_AGE
    ):
        raise EntryBlocked("account_history", "incomplete or stale USD account history")
    openings = []
    previous = None
    digest = hashlib.sha256()
    db = journal.db
    has_pin_table = db.execute("SELECT 1 FROM sqlite_master WHERE name='paper_history'").fetchone()
    checkpoint = (
        db.execute("SELECT stamp,digest FROM paper_history WHERE id=1").fetchone()
        if has_pin_table
        else None
    )
    try:
        saved = risk_checkpoint(db)
    except ValueError as exc:
        raise EntryBlocked("account_history", str(exc)) from exc
    prefix_matches = checkpoint is None
    expected: RiskCheckpoint | None = None
    resume = 0
    for index, mark in enumerate(marks):
        if (
            type(mark.session) is not date
            or any(
                type(v) is not int
                for v in (mark.at, mark.equity, mark.net_transfers, mark.outside_costs)
            )
            or mark.outside_costs < 0
            or (
                previous
                and (
                    mark.at <= previous.at
                    or mark.session < previous.session
                    or mark.outside_costs < previous.outside_costs
                )
            )
        ):
            raise EntryBlocked("account_history", "invalid or out-of-order account mark")
        if previous is None or mark.session != previous.session:
            openings.append((mark.session, mark.at))
        previous = mark
        digest.update(
            f"{mark.session},{mark.at},{mark.equity},{mark.net_transfers},{mark.outside_costs}\n".encode()
        )
        if checkpoint == (mark.at, digest.hexdigest()):
            prefix_matches = True
        if saved and mark.at <= saved.stamp:
            expected = advance_checkpoint(expected, mark)
            if mark.at == saved.stamp:
                resume = index + 1
    if (
        tuple(openings) != history.session_openings
        or not prefix_matches
        or (saved and (not checkpoint or saved.stamp > checkpoint[0] or not resume))
    ):
        raise EntryBlocked("account_history", "missing opening or unverified journal history")

    if saved != expected:
        raise EntryBlocked(
            "account_history", "risk checkpoint differs from verified account history"
        )
    if on_verified is not None:
        on_verified()

    # Commit the inception mark and its verified tape together. Later interruptions
    # can resume at a known checkpoint without treating a missing anchor as fresh.
    with db:
        if saved is None:
            db.execute("BEGIN")
            assess(journal, marks[0], Stress(0, 0, 0, 0, 0), now=now, max_age=MAX_MARK_AGE)
            resume = 1
        db.execute(
            "CREATE TABLE IF NOT EXISTS paper_history "
            "(id INTEGER PRIMARY KEY, stamp INT, digest TEXT)"
        )
        db.execute(
            "INSERT OR REPLACE INTO paper_history VALUES (1,?,?)",
            (marks[-1].at, digest.hexdigest()),
        )
    for mark in marks[resume:]:
        assess(journal, mark, Stress(0, 0, 0, 0, 0), now=now, max_age=MAX_MARK_AGE)
    return marks[-1]


def _usd_cents(value: Any) -> int:
    # IB returns strings including empty/unset values. Bound the integral part to
    # exclude the API max-double sentinel and require exact USD minor units.
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,15}(?:\.[0-9]{1,2}0*)?", value):
        raise EntryBlocked("paper_margin", "missing or invalid USD what-if amount")
    return int(Decimal(value) * 100)


def preview_margin(ib: Any, contract: Any, order: Any, mark: AccountMark) -> int:
    """Translate account-wide post-entry margin into B4's one-slot equity test."""
    state = ib.whatIfOrder(contract, order)
    if getattr(state, "warningText", None) != "":
        raise EntryBlocked("paper_margin", "missing or qualified what-if response")
    initial = _usd_cents(getattr(state, "initMarginAfter", None))
    maintenance = _usd_cents(getattr(state, "maintMarginAfter", None))
    collateral = _usd_cents(getattr(state, "equityWithLoanAfter", None))
    if min(initial, maintenance, collateral) <= 0:
        raise EntryBlocked("paper_margin", "no positive post-entry margin or collateral")
    return max(initial, maintenance) + max(0, mark.equity - collateral)
