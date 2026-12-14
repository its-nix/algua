"""Offline intake of source observations for paper risk replay.

The recorder and cash ledger independently number their USD observations from 1
at pilot inception. Ledger balances are cumulative through the exact mark time;
their source publication time may be later. Neither a signed row nor a sequence
of signed rows establishes upstream coverage. This module issues no watermarks.
"""

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Literal

from algua.futures.account import AccountMark
from algua.futures.offline_desk import EntryBlocked
from algua.primitives.ssh_signature import SignatureError, verify_signature


@dataclass(frozen=True)
class EquityObservation:
    account: str
    sequence: int
    session: date
    at: int
    equity: int


@dataclass(frozen=True)
class LedgerObservation:
    account: str
    sequence: int
    through: int
    published_at: int
    net_transfers: int
    outside_costs: int


Observation = EquityObservation | LedgerObservation


def _source(row: Observation) -> Literal["equity", "ledger"]:
    return "equity" if isinstance(row, EquityObservation) else "ledger"


def signing_payload(row: Observation) -> str:
    """Canonical signed JSON. The SSH namespace also binds the USD unit and role."""
    fields = asdict(row)
    if isinstance(row, EquityObservation):
        fields["session"] = row.session.isoformat()
    return json.dumps(fields, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _blocked(reason: str) -> EntryBlocked:
    return EntryBlocked("account_history", reason)


class PaperHistoryRecords:
    """Local durable copy. The caller supplies a separate, trusted source-key anchor."""

    def __init__(self, path: Path, source_signers: Path):
        self.path = path
        self.source_signers = source_signers

    def _verify(self, role: str, payload: str, signature: bytes) -> None:
        try:
            principal = verify_signature(
                self.source_signers, payload, signature, namespace=f"algua-paper-usd-v1-{role}"
            )
        except (OSError, SignatureError) as exc:
            raise _blocked("source verifier unavailable") from exc
        if principal != role:
            raise _blocked("unverified paper history source")

    def append(self, row: Observation, signature: bytes) -> None:
        payload = signing_payload(row)
        role = _source(row)
        self._verify(role, payload, signature)
        # Keep conflicting authenticated versions as evidence. Retrying one version
        # after a restart cannot silently select it over the other.
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS observations (
                account TEXT NOT NULL, role TEXT NOT NULL, seq INTEGER NOT NULL,
                payload TEXT NOT NULL, signature BLOB NOT NULL,
                PRIMARY KEY (account, role, seq, payload))""")
            db.execute(
                "INSERT INTO observations VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING",
                (row.account, role, row.sequence, payload, signature),
            )

            versions = db.execute(
                "SELECT COUNT(*) FROM observations WHERE account=? AND role=? AND seq=?",
                (row.account, role, row.sequence),
            ).fetchone()[0]
        if versions != 1:
            raise _blocked("conflicting authenticated source observations")

    def replay(
        self, account: str, *, inception: int, through: int, now: int
    ) -> tuple[AccountMark, ...]:
        """Recover observations only. The requested interval must have both endpoints."""
        try:
            uri = self.path.resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True)) as db:
                records = db.execute(
                    "SELECT role,seq,payload,signature FROM observations "
                    "WHERE account=? ORDER BY seq,role",
                    (account,),
                )
                return self._replay(records, account, inception, through, now)
        except EntryBlocked:
            raise
        except (sqlite3.Error, KeyError, TypeError, ValueError, OverflowError) as exc:
            raise _blocked("missing or malformed paper history records") from exc

    def _replay(
        self, records: sqlite3.Cursor, account: str, inception: int, through: int, now: int
    ) -> tuple[AccountMark, ...]:
        marks: list[AccountMark] = []
        equity: EquityObservation | None = None
        last_publication = -1
        for role, seq, payload, signature in records:
            expected_role = "equity" if equity is None else "ledger"
            if role != expected_role or seq != len(marks) + 1:
                raise _blocked("missing, discontinuous or conflicting source observations")
            self._verify(role, payload, signature)
            fields = json.loads(payload)
            if fields["account"] != account or fields["sequence"] != seq:
                raise _blocked("source identity or sequence mismatch")
            if any(
                type(v) is not int for k, v in fields.items() if k not in {"account", "session"}
            ):
                raise _blocked("invalid source amounts or timestamps")
            if role == "equity":
                fields["session"] = date.fromisoformat(fields["session"])
                equity = EquityObservation(**fields)
                if signing_payload(equity) != payload:
                    raise _blocked("ambiguous equity observation encoding")
                continue
            ledger = LedgerObservation(**fields)
            if signing_payload(ledger) != payload:
                raise _blocked("ambiguous ledger observation encoding")
            assert equity is not None
            if (
                ledger.through != equity.at
                or not inception <= equity.at <= ledger.published_at <= now
                or ledger.published_at < last_publication
                or ledger.outside_costs < 0
                or (
                    marks
                    and (
                        equity.at <= marks[-1].at
                        or equity.session < marks[-1].session
                        or ledger.outside_costs < marks[-1].outside_costs
                    )
                )
            ):
                raise _blocked("inconsistent mark or cash ledger history")
            marks.append(
                AccountMark(
                    equity.session,
                    equity.at,
                    equity.equity,
                    ledger.net_transfers,
                    ledger.outside_costs,
                )
            )
            equity = None
            last_publication = ledger.published_at
        if equity or not marks or marks[0].at != inception or marks[-1].at != through:
            raise _blocked("missing mark or ledger coverage at requested boundary")
        return tuple(marks)
