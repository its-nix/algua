"""Consume attended paper decisions independently of the risk checkpoint."""

import sqlite3
from contextlib import closing
from pathlib import Path

from algua.futures.journal import Journal
from algua.futures.offline_desk import EntryBlocked


def consume_decision(journal: Journal, path: Path, close: int, batch: str) -> None:
    """Caller holds the account execution lock. Commit the input before selecting a winner."""
    # Existing installations consumed bars in the risk journal. Honor that high-water
    # mark without writing to a database whose checkpoint has yet to be verified.
    if journal.db.execute("SELECT 1 FROM sqlite_master WHERE name='b5_cursor'").fetchone():
        if journal.db.execute("SELECT 1 FROM b5_cursor WHERE id=1 AND bar>=?", (close,)).fetchone():
            raise EntryBlocked("replayed_bar", "decision already consumed or out of order")

    try:
        with closing(sqlite3.connect(path.with_suffix(".decisions.sqlite"))) as db, db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "CREATE TABLE IF NOT EXISTS decisions "
                "(bar INTEGER PRIMARY KEY, batch TEXT NOT NULL)"
            )
            changed = db.execute(
                "INSERT INTO decisions SELECT ?,? WHERE NOT EXISTS "
                "(SELECT 1 FROM decisions WHERE bar>=?)",
                (close, batch, close),
            ).rowcount
            if not changed:
                raise EntryBlocked("replayed_bar", "decision already consumed or out of order")
    except sqlite3.Error as exc:
        raise EntryBlocked("decision_store", "cannot commit paper decision") from exc
