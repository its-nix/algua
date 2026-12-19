"""The funnel's record: every idea's exact code and every setting ever scored (rules 4 and 5).

Rows are added, never changed. An idea's source is frozen at its first test; the same name with
other code is refused, because a changed idea is a new idea. Its theme and tag (``funnel.tag``) are
kept with it then, and never changed by a later test, a sheet edit or the idea's own code.
"""

import hashlib
import json
import os
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from algua.funnel.tag import tagged

BUSY_S = 300.0  # long runs share the file

TABLES = """
create table if not exists ideas (
    id text primary key, sha text unique not null, source text not null, created text not null);
create table if not exists attempts (
    idea text not null references ideas (id), step text not null, fixes text not null,
    params text not null, version text not null, created text not null, result text not null,
    primary key (idea, step, fixes, params));
create table if not exists origins (
    id text primary key references ideas (id), theme text not null, tagged integer not null);
"""


def ledger_path() -> Path:
    return Path(os.environ.get("ALGUA_FUNNEL_LEDGER")
                or Path.home() / "algua-data" / "funnel" / "ledger" / "ledger.db")


@dataclass(frozen=True)
class Attempt:
    idea: str
    step: str  # test, fix, nearby or screen
    fixes: tuple[str, ...]
    params: dict[str, int]
    result: dict[str, Any]


class Refused(ValueError):
    """The funnel will not take this idea or step, however often it is asked."""


class Ledger:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(self._open()) as db:
            db.executescript(TABLES)

    def _open(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=BUSY_S)

    def freeze(self, idea: str, source: str, theme: str = "owner") -> None:
        """Keep the exact code of a new idea and where it came from; refuse a known name or code in
        any other pairing. ``theme``: the ``from`` of its row, by hand the owner."""
        sha = hashlib.sha256(source.encode()).hexdigest()
        with closing(self._open()) as db, db:
            found = db.execute("select id, sha from ideas where id = ? or sha = ?",
                               (idea, sha)).fetchall()
            for known, code in found:
                if (known, code) != (idea, sha):
                    raise Refused(f"{idea}: already tested as {known} with "
                                     f"{'the same' if code == sha else 'other'} code; "
                                     "a changed idea needs a new name")
            if not found:
                db.execute("insert into ideas values (?, ?, ?, ?)", (idea, sha, source, _now()))
                db.execute("insert into origins values (?, ?, ?)", (idea, theme, tagged(theme)))

    def source(self, idea: str) -> str:
        with closing(self._open()) as db:
            row = db.execute("select source from ideas where id = ?", (idea,)).fetchone()
        if row is None:
            raise ValueError(f"{idea}: not tested yet")
        return row[0]

    def origin(self, idea: str) -> dict[str, Any]:
        """Its theme, tag and freeze time. An idea frozen before tags were kept has no theme and
        counts as tagged: nothing shows it was blind."""
        with closing(self._open()) as db:
            row = db.execute("select i.created, o.theme, o.tagged from ideas i left join origins o "
                             "on o.id = i.id where i.id = ?", (idea,)).fetchone()
        if row is None:
            raise ValueError(f"{idea}: not tested yet")
        return {"frozen": row[0], "theme": row[1], "tagged": row[2] is None or bool(row[2])}

    def add(self, attempts: Sequence[Attempt], version: str) -> None:
        """All of them or none."""
        with closing(self._open()) as db, db:
            db.executemany("insert into attempts values (?, ?, ?, ?, ?, ?, ?)", [(
                a.idea, a.step, json.dumps(a.fixes), json.dumps(a.params, sort_keys=True), version,
                _now(), json.dumps(a.result)) for a in attempts])

    def attempts(self, idea: str | None = None, steps: Sequence[str] = ()) -> list[Attempt]:
        """In the order they were made."""
        with closing(self._open()) as db:
            rows = db.execute("select idea, step, fixes, params, result from attempts "
                              "order by rowid").fetchall()
        return [Attempt(i, s, tuple(json.loads(f)), json.loads(p), json.loads(r))
                for i, s, f, p, r in rows
                if (idea is None or i == idea) and (not steps or s in steps)]


def count(path: Path) -> int | None:
    """Settings ever scored in the ledger at ``path``, read-only; None when there is none."""
    if not path.exists():
        return None
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True,
                                 timeout=BUSY_S)) as db:
        return int(db.execute("select count(*) from attempts where step != 'screen'").fetchone()[0])


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
