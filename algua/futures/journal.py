"""Offline one-slot MES journal. All inputs are synthetic account-wide paper evidence.

One canonical database per paper account. Hold its execution lock from snapshot acquisition
through intent commit. No transport or broker API lives here. Synthetic refs stand in for
correlated broker identities; the adapter must establish those identities and effective terms.
"""

from __future__ import annotations

import fcntl
import sqlite3
from collections import Counter
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import astuple, dataclass
from pathlib import Path

from algua.futures.account import AccountMark, Stress, assess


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
    quiescent: bool
    problems: tuple[str, ...]


_SCHEMA = """
CREATE TABLE IF NOT EXISTS desk(account TEXT PRIMARY KEY, package TEXT);
CREATE TABLE IF NOT EXISTS legs(ref TEXT PRIMARY KEY, episode TEXT, contract INTEGER,
    role TEXT, side INTEGER, parent TEXT, grp TEXT, price INTEGER, expiry INTEGER, release INTEGER);
CREATE TABLE IF NOT EXISTS acknowledged(ref TEXT PRIMARY KEY, broker_id TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS terminal(ref TEXT PRIMARY KEY, status TEXT);
CREATE TABLE IF NOT EXISTS fills(execution TEXT PRIMARY KEY, ref TEXT,
    ticks INTEGER, sequence INTEGER);
CREATE TABLE IF NOT EXISTS fees(execution TEXT PRIMARY KEY, cents INTEGER);
CREATE TABLE IF NOT EXISTS incidents(reason TEXT PRIMARY KEY);
"""
_TERMINAL = {"filled", "cancelled", "unsent", "rejected"}


@contextmanager
def paper_journal(path: Path, account: str) -> Iterator[Journal]:
    """Process death releases flock; committed intents remain unresolved on reopen."""
    path = path.resolve()
    with path.with_name(path.name + ".lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA synchronous=FULL")
            db.executescript(_SCHEMA)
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
        self._idle = False
        self._exposed: Leg | None = None

    def _consume_snapshot(self) -> None:
        self._idle = False
        self._exposed = None

    def change_package(self, package: str) -> None:
        if not self._idle or not package:
            raise ValueError("package change requires reconciled quiescence")
        self._consume_snapshot()
        with self.db:
            self.db.execute("UPDATE desk SET package=?", (package,))

    def _record(self, legs: tuple[Leg, ...]) -> None:
        self._consume_snapshot()
        with self.db:
            self.db.executemany(
                "INSERT INTO legs VALUES (?,?,?,?,?,?,?,?,?,?)", [astuple(leg) for leg in legs]
            )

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
    ) -> tuple[Leg, ...]:
        """Commit the whole expected bracket before returning any staging references."""
        if not self._idle or not episode or type(contract) is not int or contract <= 0:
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
                episode + "/G",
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
        self._record(legs)
        return legs

    def force_close(self, episode: str) -> Leg:
        """Journal one synthetic late join only after matching open exposure and all exits."""
        p = self._exposed
        if p is None or p.episode != episode:
            raise ValueError("forced close unresolved or exposure unverified")
        leg = Leg(
            episode + "/F",
            episode,
            p.contract,
            "F",
            -p.side,
            None,
            episode + "/G",
            None,
            None,
            None,
        )
        self._record((leg,))
        return leg

    def _incident(self, reason: str) -> None:
        # A contradictory execution/identity requires attended resolution across restarts.
        self.db.execute("INSERT OR IGNORE INTO incidents VALUES (?)", (reason,))

    def _ingest(self, snapshot: Snapshot, legs: dict[str, Leg]) -> None:
        for event in snapshot.fills:
            if (
                not event.execution
                or event.ref not in legs
                or type(event.ticks) is not int
                or type(event.sequence) is not int
                or event.sequence < 0
                or event.ticks <= 0
            ):
                self._incident("unknown or invalid fill")
                continue
            self.db.execute("INSERT OR IGNORE INTO fills VALUES (?,?,?,?)", astuple(event))
            row = self.db.execute(
                "SELECT ref,ticks,sequence FROM fills WHERE execution=?", (event.execution,)
            ).fetchone()
            if row != (event.ref, event.ticks, event.sequence):
                self._incident("conflicting execution " + event.execution)
        for fee in snapshot.fees:
            if not fee.execution or type(fee.cents) is not int or fee.cents < 0:
                self._incident("invalid commission")
                continue
            self.db.execute("INSERT OR IGNORE INTO fees VALUES (?,?)", astuple(fee))
            if self.db.execute(
                "SELECT cents FROM fees WHERE execution=?", (fee.execution,)
            ).fetchone() != (fee.cents,):
                self._incident("conflicting fee " + fee.execution)

    def reconcile(self, snapshot: Snapshot) -> Recovery:
        self._consume_snapshot()
        if snapshot.account != self.account:
            return Recovery(False, ("wrong account",))
        legs = {row[0]: Leg(*row) for row in self.db.execute("SELECT * FROM legs")}
        problems: set[str] = set()
        status: dict[str, str] = {}
        with self.db:
            self._ingest(snapshot, legs)
            for order in snapshot.orders:
                ref = order.leg.ref
                if legs.get(ref) != order.leg:
                    problems.add("unexpected order " + ref)
                    continue
                if ref in status and status[ref] != order.status:
                    problems.add("ambiguous status " + ref)
                status[ref] = order.status
                if order.broker_id:
                    if order.status == "unsent":
                        self._incident("unsent leg has broker ID " + ref)
                    self.db.execute(
                        "INSERT OR IGNORE INTO acknowledged VALUES (?,?)", (ref, order.broker_id)
                    )
                    bound = self.db.execute(
                        "SELECT broker_id FROM acknowledged WHERE ref=?", (ref,)
                    ).fetchone()
                    if bound != (order.broker_id,):
                        self._incident("conflicting broker identity " + ref)
                elif order.status not in {"unsent", "rejected"}:
                    problems.add("unverified broker identity " + ref)
                if order.status in _TERMINAL:
                    self.db.execute(
                        "INSERT OR IGNORE INTO terminal VALUES (?,?)", (ref, order.status)
                    )
                if order.status == "rejected":
                    self._incident("rejected " + ref)
            for (ref,) in self.db.execute("SELECT ref FROM acknowledged"):
                if status.get(ref) == "unsent":
                    self._incident("acknowledged leg reported unsent " + ref)
            for ref, final in self.db.execute("SELECT * FROM terminal"):
                if status.get(ref) != final:
                    problems.add("terminal history mismatch " + ref)
            problems.update(row[0] for row in self.db.execute("SELECT reason FROM incidents"))

        if not snapshot.complete:
            problems.add("incomplete account history")
        fills = {Fill(*row) for row in self.db.execute("SELECT * FROM fills")}
        fees = {Fee(*row) for row in self.db.execute("SELECT * FROM fees")}
        if (
            fills != set(snapshot.fills)
            or fees != set(snapshot.fees)
            or {f.execution for f in fills} != {fee.execution for fee in fees}
        ):
            problems.add("incomplete execution or commission history")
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
            if state not in _TERMINAL | {"working"}:
                problems.add("unresolved leg " + leg.ref)
            if count != int(state == "filled"):
                problems.add("execution/status mismatch " + leg.ref)
            positions[leg.contract] += leg.side * count
        if positions != Counter(snapshot.positions):
            problems.add("account position mismatch")

        exposed = None
        for parent in (leg for leg in legs.values() if leg.role == "P"):
            episode = parent.episode
            exposed_qty = position_path[episode]
            parent_state = status.get(parent.ref)
            children = [status.get(episode + "/" + role) for role in ("S", "L", "T")]
            if exposed_qty or parent_state == "working":
                if any(state != "working" for state in children):
                    problems.add("unverified protection " + episode)
                if exposed_qty and episode + "/F" not in legs:
                    exposed = parent
            elif parent_state in _TERMINAL and "working" in children:
                problems.add("working orphaned exit " + episode)
        if not problems:
            self._exposed = exposed
        self._idle = (
            not problems
            and not any(positions.values())
            and all(state in _TERMINAL for state in status.values())
        )
        return Recovery(self._idle, tuple(sorted(problems)))

    def at_risk_contracts(self) -> int:
        """A parent with no proven terminal outcome can still fill. Never net pending exits."""
        pending = self.db.execute("""
            SELECT count(*) FROM legs l LEFT JOIN terminal t USING(ref)
            WHERE role='P' AND (t.ref IS NULL OR t.status='filled')
              AND NOT EXISTS (SELECT 1 FROM fills f WHERE f.ref=l.ref)
        """).fetchone()[0]
        open_qty = self.db.execute("""
            SELECT coalesce(sum(abs(q)),0) FROM
            (SELECT sum(side) q FROM fills JOIN legs USING(ref) GROUP BY episode)
        """).fetchone()[0]
        return int(pending + open_qty)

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
