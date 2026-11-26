"""Consume B2 signatures as offline journal history under the B4 execution lock."""

from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from typing import Any

from algua.futures.desk_signing import DeskVerifier
from algua.futures.journal import Journal, paper_journal


class _JournalVerifier(DeskVerifier):
    def __init__(self, anchor: Path, journal: Journal):
        super().__init__(anchor)
        self._journal = journal

    def consume(self, data: bytes, signature: Path, current_desk: dict[str, Any]) -> None:
        journal = self._journal
        if current_desk.get("account") != journal.account:
            raise ValueError("wrong journal account")
        with self._verified(data, signature, current_desk) as nonce:
            journal.consume_quiescence()
            with journal.db:
                inserted = journal.db.execute(
                    "INSERT INTO b2_receipts(nonce, digest, package) VALUES (?, ?, ?) "
                    "ON CONFLICT(nonce) DO NOTHING",
                    (nonce, sha256(data).hexdigest(), data),
                ).rowcount
                if not inserted:
                    raise ValueError("package nonce already consumed")


@contextmanager
def offline_package_session(
    path: Path, account: str, disposable_signers: Path
) -> Iterator[tuple[Journal, DeskVerifier]]:
    """Start a fresh synthetic journal. Reopen history with paper_journal for inspection.

    A restored journal cannot establish account-wide fencing. It cannot start this
    ceremony, even with a fresh signature and a complete synthetic snapshot.
    """
    with paper_journal(path, account, new_only=True) as journal:
        with journal.db:
            journal.db.execute(
                "CREATE TABLE b2_receipts(nonce TEXT PRIMARY KEY NOT NULL, "
                "digest TEXT UNIQUE NOT NULL, package BLOB NOT NULL)"
            )
        yield journal, _JournalVerifier(disposable_signers, journal)
