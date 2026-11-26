"""Offline one-slot MES journal. All inputs are synthetic account-wide paper evidence.

One canonical database per paper account. Hold its execution lock from snapshot acquisition
through intent commit. No transport or broker API lives here. Synthetic refs stand in for
correlated broker identities; the adapter must establish those identities and effective terms.
"""

from __future__ import annotations

import fcntl
import sqlite3
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import astuple
from pathlib import Path

from algua.futures._journal_evidence import (
    SCHEMA,
    TERMINAL,
    Bracket,
    Fee,
    Fill,
    Leg,
    Order,
    Recovery,
    Snapshot,
    order_evidence,
)
from algua.futures._journal_positions import reconcile_positions
from algua.futures.account import AccountMark, Stress, assess

__all__ = [
    "Bracket",
    "Fee",
    "Fill",
    "Journal",
    "Leg",
    "Order",
    "Recovery",
    "Snapshot",
    "paper_journal",
]


@contextmanager
def paper_journal(path: Path, account: str, *, new_only: bool = False) -> Iterator[Journal]:
    """Process death releases flock; committed intents remain unresolved on reopen."""
    path = path.resolve()
    with path.with_name(path.name + ".lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if new_only:
            # An existing journal could be an unfenced backup, even if it looks empty.
            path.touch(mode=0o600, exist_ok=False)
        with closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA synchronous=FULL")
            db.executescript(SCHEMA)
            with db:
                existing = db.execute("SELECT account FROM desk").fetchone()
                if existing is None:
                    db.execute("INSERT INTO desk(account) VALUES (?)", (account,))
                elif existing != (account,):
                    raise ValueError("wrong paper account")
            yield Journal(db, account)


class Journal:
    def __init__(self, db: sqlite3.Connection, account: str):
        self.db = db
        self.account = account
        self._last_recovery: Recovery | None = None
        self._closeable_stop: Leg | None = None

    @property
    def last_recovery(self) -> Recovery | None:
        """Latest locked reconciliation, or None on reopen or after consuming its evidence.

        Before deriving account equity from marked_pnl, reconcile a current snapshot and
        require an empty problems tuple. A close intent consumes that snapshot too.
        """
        return self._last_recovery

    def _consume_snapshot(self) -> None:
        self._last_recovery = None
        self._closeable_stop = None

    def consume_quiescence(self) -> None:
        if not (self._last_recovery and self._last_recovery.quiescent):
            raise ValueError("package change requires reconciled quiescence")
        self._consume_snapshot()

    def _record(
        self, legs: tuple[Leg, ...], bind_episode: Callable[[str], None] | None = None
    ) -> None:
        self._consume_snapshot()
        with self.db:
            self.db.executemany(
                "INSERT INTO legs VALUES (?,?,?,?,?,?,?,?,?,?)", [astuple(leg) for leg in legs]
            )
            if bind_episode is not None:
                bind_episode(legs[0].episode)

    def stage(
        self,
        episode: str,
        contract: int,
        side: int,
        mark: AccountMark,
        stress: Stress,
        *,
        bracket: Bracket,
        now: int,
        max_age: int,
        bind_episode: Callable[[str], None] | None = None,
    ) -> tuple[Leg, ...]:
        """Commit the whole expected bracket before returning any staging references."""
        if (
            not (self._last_recovery and self._last_recovery.quiescent)
            or not episode
            or type(contract) is not int
            or contract <= 0
        ):
            raise ValueError("cannot stage episode")
        if type(side) is not int or side not in (-1, 1):
            raise ValueError("expected one signed contract")
        if self.db.execute("SELECT 1 FROM legs WHERE episode=?", (episode,)).fetchone():
            raise ValueError("episode already used")
        bracket.validate(side, now)
        if stress.stop_loss_each < abs(bracket.entry - bracket.stop) * 125:
            raise ValueError("stress understates the entry-to-stop distance")
        if stress.proposed != 1:
            raise ValueError("stress must cover the proposed entry")
        result = assess(self, mark, stress, now=now, max_age=max_age)
        if result.breaches:
            raise ValueError("entry blocked: " + ", ".join(result.breaches))
        p = Leg(
            episode + "/P",
            episode,
            contract,
            "P",
            side,
            None,
            None,
            bracket.entry,
            bracket.entry_expiry,
            None,
        )
        children = tuple(
            Leg(
                episode + "/" + role,
                episode,
                contract,
                role,
                -side,
                p.ref,
                f"probe-{episode}",
                price,
                None,
                release,
            )
            for role, price, release in (
                ("S", bracket.stop, None),
                ("L", bracket.target, None),
                ("T", None, bracket.timed_release),
            )
        )
        legs = (p, *children)
        self._record(legs, bind_episode)
        return legs

    @property
    def closeable_episode(self) -> str | None:
        """Episode whose reconciled resting stop can be joined by one close."""
        return self._closeable_stop.episode if self._closeable_stop is not None else None

    def force_close(self, episode: str) -> Leg:
        """Journal one synthetic late join only after matching open exposure and all exits."""
        stop = self._closeable_stop
        if stop is None or stop.episode != episode:
            raise ValueError("forced close unresolved or exposure unverified")
        leg = Leg(
            episode + "/F",
            episode,
            stop.contract,
            "F",
            stop.side,
            None,
            stop.group,
            None,
            None,
            None,
        )
        self._record((leg,))
        return leg

    def reconcile(self, snapshot: Snapshot) -> Recovery:
        self._consume_snapshot()
        if snapshot.account != self.account:
            self._last_recovery = Recovery(False, ("wrong account",))
            return self._last_recovery
        with self.db:
            result, exposed = self._reconcile(snapshot)
        self._closeable_stop = exposed
        self._last_recovery = result
        return result

    def _reconcile(self, snapshot: Snapshot) -> tuple[Recovery, Leg | None]:
        legs = {row[0]: Leg(*row) for row in self.db.execute("SELECT * FROM legs")}
        problems: set[str] = set()
        accounting: set[str] = set()
        status = order_evidence(self.db, snapshot, legs, problems, accounting)

        if not snapshot.complete:
            problems.add("incomplete account history")
        fills = {Fill(*row) for row in self.db.execute("SELECT * FROM fills")}
        fees = {Fee(*row) for row in self.db.execute("SELECT * FROM fees")}
        executions = {f.execution for f in fills}
        fee_ids = {fee.execution for fee in fees}
        if fills != set(snapshot.fills) or fee_ids - executions:
            problems.add("incomplete execution history")
        if fees != set(snapshot.fees) or executions - fee_ids:
            accounting.add("incomplete commission history")
        if len({f.sequence for f in fills}) != len(fills):
            problems.add("ambiguous execution ordering")
        position_path: Counter[str] = Counter()
        closed: set[str] = set()
        for fill in sorted(fills, key=lambda f: f.sequence):
            leg = legs[fill.ref]
            position_path[leg.episode] += leg.side
            parent = legs[leg.episode + "/P"]
            if leg.episode in closed or position_path[leg.episode] not in (0, parent.side):
                problems.add("invalid execution path " + leg.episode)
            if not position_path[leg.episode]:
                closed.add(leg.episode)
        counts = Counter(f.ref for f in fills)
        positions: Counter[int] = Counter()
        for leg in legs.values():
            count = counts[leg.ref]
            state = status.get(leg.ref)
            if state not in TERMINAL | {"working"}:
                problems.add("unresolved leg " + leg.ref)
            if count != int(state == "filled"):
                problems.add("execution/status mismatch " + leg.ref)
            positions[leg.contract] += leg.side * count

        observed_refs = {order.leg.ref for order in snapshot.orders}
        exposed = None
        for parent in (leg for leg in legs.values() if leg.role == "P"):
            episode = parent.episode
            exposed_qty = position_path[episode]
            parent_state = status.get(parent.ref)
            children = [status.get(episode + "/" + role) for role in ("S", "L", "T")]
            if exposed_qty or parent_state == "working":
                if any(state != "working" for state in children):
                    problems.add("unverified protection " + episode)
                close_ref = episode + "/F"
                if exposed_qty and close_ref not in legs and close_ref not in observed_refs:
                    exposed = legs.get(episode + "/S")
            elif parent_state in TERMINAL and "working" in (*children, status.get(episode + "/F")):
                problems.add("working orphaned exit " + episode)
        reconcile_positions(self.db, snapshot.positions, positions, problems)
        if problems or (exposed is not None and self.at_risk_contracts() != 1):
            exposed = None
        problems.update(accounting)
        idle = (
            not problems
            and not any(positions.values())
            and all(state in TERMINAL for state in status.values())
        )
        return Recovery(idle, tuple(sorted(problems))), exposed

    def at_risk_contracts(self) -> int:
        """A parent with no proven terminal outcome can still fill. Never net pending exits."""
        pending = self.db.execute("""
            SELECT count(*) FROM legs l LEFT JOIN trusted_terminal t USING(ref)
            WHERE role='P' AND (t.ref IS NULL OR t.status='filled')
              AND NOT EXISTS (SELECT 1 FROM fills f WHERE f.ref=l.ref)
        """).fetchone()[0]
        open_qty = self.db.execute("""
            SELECT coalesce(sum(abs(q)),0) FROM
            (SELECT sum(side) q FROM fills JOIN legs USING(ref) GROUP BY episode)
        """).fetchone()[0]
        # Once another exit flattens an episode, its late join can open a reverse position.
        # Count its committed intent even before acknowledgement or after an omitted report.
        orphan_closes = self.db.execute("""
            SELECT count(*) FROM legs l LEFT JOIN trusted_terminal t USING(ref)
            WHERE role='F' AND (t.ref IS NULL OR t.status='filled')
              AND NOT EXISTS (SELECT 1 FROM fills f WHERE f.ref=l.ref)
              AND (SELECT sum(side) FROM fills JOIN legs USING(ref) WHERE episode=l.episode)=0
        """).fetchone()[0]
        return int(pending + open_qty + orphan_closes)

    def marked_pnl(self, marks: dict[int, int]) -> int:
        """Attributed trading P&L in cents. Only open contracts require a mark."""
        total = 0
        for contract, qty, basis in self.db.execute(
            "SELECT contract,sum(side),sum(side*ticks) FROM fills JOIN legs USING(ref) "
            "GROUP BY contract"
        ):
            mark = marks.get(contract, 0)
            if qty and (type(mark) is not int or mark <= 0):
                raise ValueError("missing or invalid MES mark")
            total += (qty * mark - basis) * 125
        return total - int(self.db.execute("SELECT coalesce(sum(cents),0) FROM fees").fetchone()[0])
