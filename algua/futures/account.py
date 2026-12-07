"""Synthetic paper account limits. USD amounts are integer cents, times UTC epoch seconds.

Feed every trusted intraday mark in chronological order, starting at the opening of the
pilot. Equity is total account net liquidation (including open P&L and accrued trading
fees). Transfers and expenses paid outside the account are cumulative since inception;
never include a cost both in equity and in outside_costs.
"""

from __future__ import annotations

from contextlib import nullcontext
from dataclasses import astuple, dataclass
from datetime import date
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    import sqlite3

    from algua.futures.journal import Journal, Snapshot


DAILY_LOSS = 40_000
PEAK_LOSS = 150_000
PILOT_LOSS = 60_000
INCUBATION_LOSS = 1_500_000


@dataclass(frozen=True)
class AccountMark:
    session: date
    at: int
    equity: int
    net_transfers: int
    outside_costs: int

    @classmethod
    def from_fills(
        cls,
        journal: Journal,
        *,
        snapshot: Snapshot,
        session: date,
        at: int,
        opening_cash: int,
        net_transfers: int,
        outside_costs: int,
        marks: dict[int, int],
    ) -> AccountMark:
        """Build synthetic net liquidation from an initially flat MES account.

        Supply complete account-wide evidence as of the mark under the journal lock.
        at is the oldest contributing quote/account observation time.
        """
        recovery = journal.reconcile(snapshot)
        if recovery.problems:
            raise ValueError("unreconciled account mark: " + ", ".join(recovery.problems))
        equity = opening_cash + net_transfers + journal.marked_pnl(marks)
        return cls(session, at, equity, net_transfers, outside_costs)


@dataclass(frozen=True)
class Stress:
    """Proposed additional quantity. The journal adds open and unresolved entries.

    Additional downside per contract from the current mark (or pending entry price) to
    stop, plus a finite adverse gap and unaccrued execution/closing costs. Margin is
    the synthetic account's requirement per contract.
    """

    proposed: int
    stop_loss_each: int
    gap_each: int
    costs_each: int
    margin_each: int


@dataclass(frozen=True)
class Assessment:
    adjusted: int
    peak: int
    stressed: int
    breaches: tuple[str, ...]
    observed: tuple[str, ...] = ()


_BASIS = "transfer_adjusted_equity_v1"


class RiskCheckpoint(NamedTuple):
    id: int
    session: str
    stamp: int
    equity: int
    transfers: int
    expenses: int
    inception: int
    pilot_start: int
    opening: int
    peak: int
    daily: int
    drawdown: int
    pilot: int
    incubation: int
    basis: str

    @property
    def latches(self) -> tuple[int, int, int, int]:
        return self.daily, self.drawdown, self.pilot, self.incubation


def risk_checkpoint(db: sqlite3.Connection) -> RiskCheckpoint | None:
    """Read only anchors computed on the current basis, including on a replay resume."""
    columns = tuple(row[1] for row in db.execute("PRAGMA table_info(risk)"))
    if not columns and not db.execute("SELECT 1 FROM legs LIMIT 1").fetchone():
        has_history = db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='paper_history'"
        ).fetchone()
        if not has_history or not db.execute("SELECT 1 FROM paper_history LIMIT 1").fetchone():
            return None
    error = "unknown risk checkpoint: authoritative account history and owner review required"
    if columns != RiskCheckpoint._fields:
        raise ValueError(error)
    rows = db.execute("SELECT * FROM risk LIMIT 2").fetchall()
    if len(rows) != 1:
        raise ValueError(error)
    row = RiskCheckpoint(*rows[0])
    if (
        row.id != 1
        or row.basis != _BASIS
        or type(row.session) is not str
        or date.fromisoformat(row.session).isoformat() != row.session
        or any(type(value) is not int for value in row[2:-1])
        or row.expenses < 0
        or row.peak < max(row.opening, row.pilot_start, row.equity - row.transfers)
        or any(value not in (0, 1) for value in row.latches)
    ):
        raise ValueError(error)
    return row


_LIMITS = ("daily", "peak", "pilot", "incubation")


def _floors(row: RiskCheckpoint) -> tuple[int, int, int, int]:
    return (
        row.opening - DAILY_LOSS,
        row.peak - PEAK_LOSS,
        row.pilot_start - PILOT_LOSS,
        row.inception - INCUBATION_LOSS + row.expenses,
    )


def advance_checkpoint(prior: RiskCheckpoint | None, mark: AccountMark) -> RiskCheckpoint:
    """Fold one chronological, observed mark into the account's risk state."""
    adjusted = mark.equity - mark.net_transfers
    session = mark.session.isoformat()
    opening = adjusted
    daily = 0
    if prior and prior.session == session:
        opening, daily = prior.opening, prior.daily
    state = RiskCheckpoint(
        id=1,
        session=session,
        stamp=mark.at,
        equity=mark.equity,
        transfers=mark.net_transfers,
        expenses=mark.outside_costs,
        inception=prior.inception if prior else adjusted,
        pilot_start=prior.pilot_start if prior else adjusted,
        opening=opening,
        peak=max(prior.peak, adjusted) if prior else adjusted,
        daily=daily,
        drawdown=prior.drawdown if prior else 0,
        pilot=prior.pilot if prior else 0,
        incubation=prior.incubation if prior else 0,
        basis=_BASIS,
    )
    daily, drawdown, pilot, incubation = (
        int(bool(hit) or adjusted <= floor)
        for hit, floor in zip(state.latches, _floors(state), strict=True)
    )
    return state._replace(daily=daily, drawdown=drawdown, pilot=pilot, incubation=incubation)


def assess(
    journal: Journal, mark: AccountMark, stress: Stress, *, now: int, max_age: int
) -> Assessment:
    """Latch observed breaches only. Restart and package replacement preserve the anchors."""
    if any(type(x) is not int for x in (*astuple(mark)[1:], *astuple(stress), now, max_age)):
        raise ValueError("expected integer cents, quantities and epoch seconds")
    if min(*astuple(stress), max_age, mark.outside_costs) < 0:
        raise ValueError("negative stress, age or external cost")
    contracts = stress.proposed + journal.at_risk_contracts()
    if contracts and min(stress.margin_each, stress.gap_each, stress.costs_each) == 0:
        raise ValueError("exposure requires margin, gap and cost allowances")
    session = mark.session.isoformat()
    adjusted = mark.equity - mark.net_transfers
    loss = contracts * (stress.stop_loss_each + stress.gap_each + stress.costs_each)
    stressed = adjusted - loss
    db = journal.db
    row = risk_checkpoint(db)
    if row and (
        mark.at < row.stamp
        or session < row.session
        or mark.outside_costs < row.expenses
        or (
            mark.at == row.stamp
            and (session, mark.equity, mark.net_transfers, mark.outside_costs)
            != (row.session, row.equity, row.transfers, row.expenses)
        )
    ):
        raise ValueError("out-of-order or conflicting account mark")
    if mark.at > now:
        observed = (
            tuple(name for name, hit in zip(_LIMITS, row.latches, strict=True) if hit)
            if row
            else ()
        )
        return Assessment(
            adjusted, row.peak if row else adjusted, stressed, (*observed, "stale"), observed
        )
    state = advance_checkpoint(row, mark)
    with nullcontext() if db.in_transaction else db:
        if row is None:
            if not db.in_transaction:
                db.execute("BEGIN")
            db.execute("""CREATE TABLE risk (
                id INTEGER PRIMARY KEY CHECK(id=1), session TEXT, stamp INTEGER, equity INTEGER,
                transfers INTEGER, expenses INTEGER, inception INTEGER, pilot_start INTEGER,
                opening INTEGER, peak INTEGER,
                daily INTEGER, drawdown INTEGER, pilot INTEGER, incubation INTEGER,
                basis TEXT NOT NULL)""")
        db.execute("INSERT OR REPLACE INTO risk VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", state)
    breaches = [
        name
        for name, floor, halt in zip(_LIMITS, _floors(state), state.latches, strict=True)
        if halt or stressed <= floor
    ]
    if now - mark.at > max_age:
        breaches.append("stale")
    if contracts and mark.equity - loss < contracts * stress.margin_each + 200_000:
        breaches.append("margin")
    observed = tuple(name for name, hit in zip(_LIMITS, state.latches, strict=True) if hit)
    return Assessment(adjusted, state.peak, stressed, tuple(breaches), observed)
