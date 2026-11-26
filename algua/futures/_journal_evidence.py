"""Durable identity, execution and order evidence for the offline paper journal."""

from __future__ import annotations

import sqlite3
from dataclasses import astuple
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from algua.futures.journal import Leg, Snapshot


TERMINAL = {"filled", "cancelled", "unsent", "rejected"}


def _incident(db: sqlite3.Connection, reason: str) -> None:
    # A contradictory execution/identity requires attended resolution across restarts.
    db.execute("INSERT OR IGNORE INTO incidents VALUES (?)", (reason,))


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
            _incident(db, "unknown or invalid fill")
            continue
        db.execute("INSERT OR IGNORE INTO fills VALUES (?,?,?,?)", astuple(event))
        row = db.execute(
            "SELECT ref,ticks,sequence FROM fills WHERE execution=?", (event.execution,)
        ).fetchone()
        if row != (event.ref, event.ticks, event.sequence):
            _incident(db, "conflicting execution " + event.execution)
    for fee in snapshot.fees:
        if not fee.execution or type(fee.cents) is not int or fee.cents < 0:
            _incident(db, "invalid commission")
            continue
        db.execute("INSERT OR IGNORE INTO fees VALUES (?,?)", astuple(fee))
        if db.execute("SELECT cents FROM fees WHERE execution=?", (fee.execution,)).fetchone() != (
            fee.cents,
        ):
            _incident(db, "conflicting fee " + fee.execution)


def order_evidence(
    db: sqlite3.Connection, snapshot: Snapshot, legs: dict[str, Leg], problems: set[str]
) -> dict[str, str]:
    status: dict[str, str] = {}
    resolved: set[tuple[str, str]] = set()
    _ingest(db, snapshot, legs)
    for order in snapshot.orders:
        ref = order.leg.ref
        if legs.get(ref) != order.leg:
            identity = (ref, order.broker_id or "")
            db.execute("INSERT OR IGNORE INTO unexpected(ref,broker_id) VALUES (?,?)", identity)
            if order.status == "filled":
                _incident(db, "unattributed unexpected fill " + ref)
            if order.broker_id and order.status in {"cancelled", "rejected"}:
                resolved.add(identity)
            else:
                problems.add("unexpected order " + ref)
            continue
        if ref in status and status[ref] != order.status:
            problems.add("ambiguous status " + ref)
        status[ref] = order.status
        if order.broker_id:
            if order.status == "unsent":
                _incident(db, "unsent leg has broker ID " + ref)
            db.execute("INSERT OR IGNORE INTO acknowledged VALUES (?,?)", (ref, order.broker_id))
            bound = db.execute("SELECT broker_id FROM acknowledged WHERE ref=?", (ref,)).fetchone()
            if bound != (order.broker_id,):
                _incident(db, "conflicting broker identity " + ref)
        elif order.status not in {"unsent", "rejected"}:
            problems.add("unverified broker identity " + ref)
        if order.status in TERMINAL:
            db.execute("INSERT OR IGNORE INTO terminal VALUES (?,?)", (ref, order.status))
        if order.status == "rejected":
            _incident(db, "rejected " + ref)
    for (ref,) in db.execute("SELECT ref FROM acknowledged"):
        if status.get(ref) == "unsent":
            _incident(db, "acknowledged leg reported unsent " + ref)
    for ref, final in db.execute("SELECT * FROM terminal"):
        if status.get(ref) != final:
            problems.add("terminal history mismatch " + ref)
    problems.update(row[0] for row in db.execute("SELECT reason FROM incidents"))
    for ref, broker_id in db.execute("SELECT ref,broker_id FROM unexpected"):
        if (ref, broker_id) not in resolved:
            problems.add(f"unresolved unexpected order {ref} ({broker_id})")
        if (
            broker_id
            and db.execute("SELECT 1 FROM acknowledged WHERE broker_id=?", (broker_id,)).fetchone()
        ):
            problems.add("ambiguous unexpected broker identity " + broker_id)
    return status
