"""Journaled paper packages and observation of their nontransmitting staging sequence."""

import json
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Never

from algua.futures.ibkr_orders import Package
from algua.futures.ibkr_readback import CLIENT_ID, Inbound, check_session, observe_staging
from algua.futures.journal import Journal, Leg
from algua.futures.offline_desk import EntryBlocked


def journal_path(account: str) -> Path:
    folder = Path.home() / ".algua" / "ibkr-paper"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return folder / (account + ".sqlite")


def load_package(journal: Journal) -> tuple[Package | None, tuple[Leg, ...]]:
    legs = tuple(Leg(*row) for row in journal.db.execute("SELECT * FROM legs ORDER BY rowid"))
    saved = journal.db.execute("SELECT package FROM desk").fetchone()[0]
    if not legs and not saved:
        return None, ()
    if not saved or len(legs) not in {4, 5}:
        raise EntryBlocked("unresolved_intent", "incomplete journaled paper package")
    values = json.loads(saved)
    return Package(
        values["contract"],
        values["orders"],
        datetime.fromisoformat(values["deadline"]),
        datetime.fromisoformat(values["release"]),
    ), legs


def persist_package(journal: Journal, package: Package) -> None:
    with journal.db:
        journal.db.execute(
            "UPDATE desk SET package=?",
            (json.dumps(asdict(package), default=lambda d: d.isoformat()),),
        )


def stage_nontransmitting(
    ib: Any,
    account: str,
    tap: Inbound,
    journal: Journal,
    episode: str,
    package: Package,
    legs: tuple[Leg, ...],
    known: dict[str, str],
    conflicts: set[tuple[str, str]],
    *,
    send: Callable[[dict], None],
    check_window: Callable[[], None],
    check_terms: Callable[[], None],
    clock: Callable[[], datetime],
) -> Never:
    staging_orders: dict[int, Leg] = {}
    staging_failure: EntryBlocked | None = None

    def inspect_staging(order_id: int, client: int, perm: int, parent_id: int, status: str) -> None:
        nonlocal staging_failure
        if status != "Submitted" or staging_failure:
            return
        leg = staging_orders.get(order_id) if client == CLIENT_ID else None
        permanent_ref = next((ref for ref, value in known.items() if value == str(perm)), None)
        if leg is None and permanent_ref is None:
            return
        if (
            not ib.isConnected()
            or ib.client.clientId != CLIENT_ID
            or ib.managedAccounts() != [account]
        ):
            staging_failure = EntryBlocked("paper_identity", "paper identity lost during staging")
        elif (
            leg is None
            or conflicts
            or (permanent_ref is not None and permanent_ref != leg.ref)
            or parent_id != package.orders[leg.role]["parentId"]
            or (leg.ref in known and known[leg.ref] != str(perm))
        ):
            staging_failure = EntryBlocked(
                "order_mismatch",
                "conflicting Submitted identity "
                f"(clientId={client}, orderId={order_id}, permId={perm})",
            )
        else:
            staging_failure = EntryBlocked(
                "staging_submitted",
                f"{leg.ref} reported Submitted before release "
                f"(clientId={client}, orderId={order_id}, permId={perm})",
            )
        record_failure(staging_failure)

    def record_failure(failure: EntryBlocked) -> None:
        with journal.db:
            journal.db.execute(
                "INSERT OR IGNORE INTO incidents(reason) VALUES (?)",
                (f"ambiguous staging {episode}: {failure.code} ({failure})",),
            )

    tap.staging_status = inspect_staging
    try:
        for count, role in enumerate(("P", "S", "L"), start=1):
            fields = package.orders[role]
            if fields["transmit"] is not False:
                raise EntryBlocked("staging_terms", "expected a nontransmitting leg")
            check_window()
            staging_orders[int(fields["orderId"])] = legs[count - 1]
            send(fields)
            # placeOrder is synchronous locally. Let queued decoder callbacks run.
            ib.sleep(0)
            check_session(ib, account, tap)

            # Each bounded read pumps the event loop and compares decoder echoes
            # with the entire intended prefix before staging another child.
            if staging_failure:
                raise staging_failure
            observed = observe_staging(ib, account, tap, package, legs[:count], known, clock)
            if staging_failure:
                raise staging_failure
            check_terms()
            # Bind the new leg's verified identity before another send. A later
            # reconnect can compare echoes even when the Gateway lost its orders.
            ref = legs[count - 1].ref
            with journal.db:
                journal.db.execute("INSERT INTO acknowledged VALUES (?,?)", (ref, observed[ref]))
            known.update(observed)
        # Even a complete PreSubmitted prefix cannot prove local retention.
        raise EntryBlocked("staging_unqualified", "broker echoes cannot prove held staging")
    except Exception as exc:
        if staging_failure:
            failure = staging_failure
        elif isinstance(exc, EntryBlocked):
            failure = exc
        elif isinstance(exc, TimeoutError):
            failure = EntryBlocked("staging_timeout", "paper staging response timed out")
        else:
            failure = EntryBlocked("staging_unknown", "paper staging observation failed")
        record_failure(failure)
        if failure is exc:
            raise
        raise failure from exc
