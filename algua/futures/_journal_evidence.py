"""Durable identity, execution and order evidence for the offline paper journal."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from dataclasses import astuple, dataclass


@dataclass(frozen=True)
class Bracket:
    """Exact MES prices in ticks; expiry and broker timer in UTC epoch seconds."""

    entry: int
    stop: int
    target: int
    entry_expiry: int
    timed_release: int

    def validate(self, side: int, now: int) -> None:
        if any(type(x) is not int or x <= 0 for x in astuple(self)):
            raise ValueError("invalid bracket terms")
        if (
            (self.entry - self.stop) * side <= 0
            or (self.target - self.entry) * side <= 0
            or min(self.entry_expiry, self.timed_release) <= now
        ):
            raise ValueError("invalid protective prices or deadlines")


@dataclass(frozen=True)
class Leg:
    ref: str
    episode: str
    contract: int
    role: str
    side: int
    parent: str | None
    group: str | None
    price_ticks: int | None
    expiry: int | None
    release: int | None

    @property
    def oca_type(self) -> int | None:
        return 1 if self.group else None

    @property
    def transmit(self) -> bool:
        return self.role in {"T", "F"}


@dataclass(frozen=True)
class Order:
    leg: Leg
    status: str
    broker_id: str | None  # synthetic permanent ID echoed for confirmed orders


@dataclass(frozen=True)
class Fill:
    execution: str
    ref: str
    ticks: int  # actual one-contract execution price in quarter-point ticks
    sequence: int  # synthetic venue execution order, independent of callback arrival


@dataclass(frozen=True)
class Fee:
    execution: str
    cents: int  # final commission for that execution (including an explicit zero)


@dataclass(frozen=True)
class Snapshot:
    """Complete normalized history since journal inception, including completed orders.

    'working' attests verified effective terms for that role (including block mode,
    timed eligibility and one-contract quantity). 'unsent' requires affirmative evidence.
    Missing, staged and pending-cancel legs cannot attest protection.
    """

    account: str
    complete: bool
    positions: dict[int, int]
    orders: tuple[Order, ...]
    fills: tuple[Fill, ...]
    fees: tuple[Fee, ...]


@dataclass(frozen=True)
class Recovery:
    """Account consumers can use a problem-free result for reconciled fill/fee accounting.

    A verified open episode can have complete accounting while quiescent is false.
    """

    quiescent: bool
    problems: tuple[str, ...]


SCHEMA = """
CREATE TABLE IF NOT EXISTS desk(account TEXT PRIMARY KEY, package TEXT);
CREATE TABLE IF NOT EXISTS legs(ref TEXT PRIMARY KEY, episode TEXT, contract INTEGER,
    role TEXT, side INTEGER, parent TEXT, grp TEXT, price INTEGER, expiry INTEGER, release INTEGER);
CREATE TABLE IF NOT EXISTS acknowledged(ref TEXT PRIMARY KEY, broker_id TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS terminal(ref TEXT PRIMARY KEY, status TEXT);
CREATE TABLE IF NOT EXISTS fills(execution TEXT PRIMARY KEY, ref TEXT,
    ticks INTEGER, sequence INTEGER);
CREATE TABLE IF NOT EXISTS fees(execution TEXT PRIMARY KEY, cents INTEGER);
CREATE TABLE IF NOT EXISTS unexpected(
    ref TEXT, broker_id TEXT, contract INTEGER, PRIMARY KEY(ref,broker_id,contract));
CREATE TABLE IF NOT EXISTS incidents(reason TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS possibly_routed(ref TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS disputed(ref TEXT, reason TEXT, PRIMARY KEY(ref, reason));
CREATE VIEW IF NOT EXISTS trusted_terminal AS
    SELECT * FROM terminal t WHERE NOT EXISTS (SELECT 1 FROM disputed d WHERE d.ref=t.ref);
CREATE TABLE IF NOT EXISTS position_gaps(contract INTEGER, quantity INTEGER, after_seq INTEGER,
    PRIMARY KEY(contract, quantity, after_seq));
"""


TERMINAL = {"filled", "cancelled", "unsent", "rejected"}


# Evidence operations. Callers own the transaction: Journal.reconcile wraps them in one
# atomic commit; the adapter commits each write before it acts on the evidence.


def record_incident(db: sqlite3.Connection, reason: str) -> None:
    # A contradictory execution/identity requires attended resolution across restarts.
    db.execute("INSERT OR IGNORE INTO incidents VALUES (?)", (reason,))


def record_disputes(db: sqlite3.Connection, disputes: Iterable[tuple[str, str]]) -> None:
    db.executemany("INSERT OR IGNORE INTO disputed VALUES (?,?)", disputes)


def acknowledgements(db: sqlite3.Connection) -> dict[str, str]:
    return dict(db.execute("SELECT ref,broker_id FROM acknowledged"))


def acknowledge(db: sqlite3.Connection, ref: str, broker_id: str) -> bool:
    """Keep the first binding. Read back so a ref or broker ID bound elsewhere disagrees."""
    db.execute("INSERT OR IGNORE INTO acknowledged VALUES (?,?)", (ref, broker_id))
    bound = db.execute("SELECT broker_id FROM acknowledged WHERE ref=?", (ref,)).fetchone()
    return bool(bound == (broker_id,))


def bind_acknowledgement(db: sqlite3.Connection, ref: str, broker_id: str) -> None:
    """Bind a newly staged leg; any existing ref or broker ID raises IntegrityError."""
    db.execute("INSERT INTO acknowledged VALUES (?,?)", (ref, broker_id))


def _ingest(db: sqlite3.Connection, snapshot: Snapshot, legs: dict[str, Leg]) -> None:
    for event in snapshot.fills:
        if (
            not event.execution
            or event.ref not in legs
            or type(event.ticks) is not int
            or type(event.sequence) is not int
            or event.sequence < 0
            or event.ticks <= 0
        ):
            record_incident(db, "unknown or invalid fill")
            continue
        db.execute("INSERT OR IGNORE INTO fills VALUES (?,?,?,?)", astuple(event))
        row = db.execute(
            "SELECT ref,ticks,sequence FROM fills WHERE execution=?", (event.execution,)
        ).fetchone()
        if row != (event.ref, event.ticks, event.sequence):
            record_incident(db, "conflicting execution " + event.execution)
    for fee in snapshot.fees:
        if not fee.execution or type(fee.cents) is not int or fee.cents < 0:
            if (
                fee.execution
                and db.execute("SELECT 1 FROM fills WHERE execution=?", (fee.execution,)).fetchone()
            ):
                record_incident(db, "invalid fee " + fee.execution)
            else:
                record_incident(db, "invalid commission")
            continue
        db.execute("INSERT OR IGNORE INTO fees VALUES (?,?)", astuple(fee))
        if db.execute("SELECT cents FROM fees WHERE execution=?", (fee.execution,)).fetchone() != (
            fee.cents,
        ):
            record_incident(db, "conflicting fee " + fee.execution)


def execution_evidence(
    db: sqlite3.Connection, snapshot: Snapshot, problems: set[str], accounting: set[str]
) -> set[Fill]:
    fills = {Fill(*row) for row in db.execute("SELECT * FROM fills")}
    fees = {Fee(*row) for row in db.execute("SELECT * FROM fees")}
    executions = {f.execution for f in fills}
    fee_ids = {fee.execution for fee in fees}
    if fills != set(snapshot.fills) or fee_ids - executions:
        problems.add("incomplete execution history")
    if fees != set(snapshot.fees) or executions - fee_ids:
        accounting.add("incomplete commission history")
    if len({f.sequence for f in fills}) != len(fills):
        problems.add("ambiguous execution ordering")
    return fills


def order_evidence(
    db: sqlite3.Connection,
    snapshot: Snapshot,
    legs: dict[str, Leg],
    problems: set[str],
    accounting: set[str],
) -> dict[str, str]:
    status: dict[str, str] = {}
    resolved: set[tuple[str, str, int]] = set()
    unverified: set[str] = set()
    rejected_without_id: set[str] = set()

    def dispute(ref: str, reason: str) -> None:
        record_disputes(db, ((ref, reason),))
        unverified.add(ref)

    _ingest(db, snapshot, legs)
    for order in snapshot.orders:
        ref = order.leg.ref
        identity = (ref, order.broker_id or "", order.leg.contract)
        if order.broker_id and order.status in {"cancelled", "rejected"}:
            resolved.add(identity)
        if ref in legs and (
            order.status not in {"unsent", "rejected", "staged"} or order.broker_id
        ):
            db.execute("INSERT OR IGNORE INTO possibly_routed VALUES (?)", (ref,))
        if legs.get(ref) != order.leg:
            db.execute("INSERT OR IGNORE INTO unexpected VALUES (?,?,?)", identity)
            if order.status == "filled":
                record_incident(db, "unattributed unexpected fill " + ref)
            if order.status not in {"cancelled", "rejected"} or not order.broker_id:
                problems.add("unexpected order " + ref)
            continue
        if ref in status and status[ref] != order.status:
            dispute(ref, "ambiguous status " + ref)
        status[ref] = order.status
        if order.broker_id:
            if order.status == "unsent":
                dispute(ref, "unsent leg has broker ID " + ref)
            if not acknowledge(db, ref, order.broker_id):
                dispute(ref, "conflicting broker identity " + ref)
        elif order.status not in {"unsent", "rejected"}:
            problems.add("unverified broker identity " + ref)
            unverified.add(ref)
        if order.status == "rejected":
            if not order.broker_id:
                rejected_without_id.add(ref)
            record_incident(db, "rejected " + ref)
    for (ref,) in db.execute("SELECT ref FROM acknowledged UNION SELECT ref FROM possibly_routed"):
        if status.get(ref) == "unsent":
            dispute(ref, "possibly routed or acknowledged leg reported unsent " + ref)
        if ref in rejected_without_id:
            unverified.add(ref)
    db.executemany(
        "INSERT OR IGNORE INTO terminal VALUES (?,?)",
        (
            (ref, state)
            for ref, state in status.items()
            if state in TERMINAL and ref not in unverified
        ),
    )
    for ref, final in db.execute("SELECT * FROM terminal"):
        if ref in status and status[ref] != final:
            dispute(ref, "contradictory terminal status " + ref)
        if status.get(ref) != final:
            problems.add("terminal history mismatch " + ref)
    for (reason,) in db.execute("SELECT reason FROM incidents"):
        # Historical journals already store conflicting final fees under this reason.
        if reason.startswith(("conflicting fee ", "invalid fee ")):
            accounting.add(reason)
        else:
            problems.add(reason)
    for ref, broker_id, contract in db.execute("SELECT ref,broker_id,contract FROM unexpected"):
        if (
            broker_id
            and db.execute(
                "SELECT 1 FROM acknowledged WHERE ref=? AND broker_id=?", (ref, broker_id)
            ).fetchone()
        ):
            dispute(ref, "conflicting order terms " + ref)
        if (ref, broker_id, contract) not in resolved:
            problems.add(f"unresolved unexpected order {ref} ({broker_id})")
        if (
            broker_id
            and db.execute(
                "SELECT 1 FROM acknowledged WHERE broker_id=? AND ref!=?", (broker_id, ref)
            ).fetchone()
        ):
            problems.add("ambiguous unexpected broker identity " + broker_id)
    problems.update(reason for (reason,) in db.execute("SELECT reason FROM disputed"))
    return status
