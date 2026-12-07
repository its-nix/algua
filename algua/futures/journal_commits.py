"""Durable journal evidence writes for the attended paper adapter.

Each operation commits (SQLite synchronous=FULL) before returning, so the evidence survives a
process death before the adapter's next broker request. Never call one while Journal.reconcile
holds its transaction: leaving the connection context would commit the partial reconciliation.
"""

from collections.abc import Iterable

from algua.futures._journal_evidence import (
    acknowledgements,
    bind_acknowledgement,
    record_disputes,
    record_incident,
)
from algua.futures.journal import Journal

__all__ = ["acknowledgements", "commit_acknowledgement", "commit_disputes", "commit_incident"]


def commit_incident(journal: Journal, reason: str) -> None:
    with journal.db:
        record_incident(journal.db, reason)


def commit_disputes(journal: Journal, disputes: Iterable[tuple[str, str]]) -> None:
    with journal.db:
        record_disputes(journal.db, disputes)


def commit_acknowledgement(journal: Journal, ref: str, broker_id: str) -> None:
    """Strict bind of a newly staged leg. A conflicting binding raises IntegrityError."""
    with journal.db:
        bind_acknowledgement(journal.db, ref, broker_id)
