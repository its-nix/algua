"""Consume B2 signatures as offline journal history under the B4 execution lock."""

from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from typing import Any

from algua.futures.desk_signing import DeskVerifier
from algua.futures.journal import Journal, paper_journal


class JournalVerifier(DeskVerifier):
    def __init__(self, anchor: Path, journal: Journal):
        super().__init__(anchor)
        self._journal = journal
        self._verified_package: bytes | None = None

    def require_current(self, journal: Journal, data: bytes) -> None:
        if journal is not self._journal or self._verified_package != data:
            raise ValueError("no verified package in this signing session")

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
            self._verified_package = data


@contextmanager
def offline_package_session(
    path: Path, account: str, disposable_signers: Path
) -> Iterator[tuple[Journal, JournalVerifier]]:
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
            journal.db.execute(
                "CREATE TABLE b2_decisions(digest TEXT PRIMARY KEY NOT NULL "
                "REFERENCES b2_receipts(digest), bar INTEGER UNIQUE NOT NULL, "
                "finished INTEGER NOT NULL DEFAULT 0, episode TEXT UNIQUE, inputs_sha256 TEXT)"
            )
            journal.db.execute("PRAGMA foreign_keys=ON")
        yield journal, JournalVerifier(disposable_signers, journal)
