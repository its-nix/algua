"""Attended one-package MES paper adapter. Each send requires an explicit paper action."""

import os
import re
from datetime import UTC, date, datetime
from functools import partial
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, PositiveInt

from algua.futures import offline_desk, paper_qualification
from algua.futures.ibkr_activity import decoded_contract_dispute
from algua.futures.ibkr_orders import build_orders
from algua.futures.ibkr_readback import (
    CLIENT_ID,
    check_session,
    identified_conflicts,
    inbound,
    readback,
)
from algua.futures.ibkr_staging import journal_path as _journal_path
from algua.futures.ibkr_staging import load_package as _expected
from algua.futures.ibkr_staging import persist_package as _persist
from algua.futures.ibkr_staging import stage_nontransmitting
from algua.futures.journal import Journal, paper_journal
from algua.futures.market import MarketSession, MESContract, closed_minute_cutoff
from algua.futures.offline_desk import EntryBlocked, select_proposal, stage_proposal
from algua.futures.paper_decisions import consume_decision


class PaperBatch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    con_id: PositiveInt
    symbol: str
    expiry: date
    roll_date: date
    trade_date: date
    opens_at: AwareDatetime
    closes_at: AwareDatetime
    bar_end: AwareDatetime
    # Preserve each member's literal wire message for the desk's strict validator.
    replies: dict[str, str]

    def session(self) -> MarketSession:
        return MarketSession(
            self.trade_date,
            self.opens_at,
            self.closes_at,
            MESContract(self.symbol, self.expiry, self.roll_date),
        )


def _library() -> Any:
    try:
        if version("ib_async") == "2.1.0":
            import ib_async

            return ib_async
    except (ImportError, PackageNotFoundError):
        pass
    raise EntryBlocked("paper_dependency", "paper adapter requires ib_async==2.1.0")


def _now() -> datetime:
    return datetime.now(UTC)


def _window(batch: PaperBatch, session: MarketSession) -> None:
    now = _now()
    if (
        not session.allows_entry(now)
        or batch.bar_end <= session.opens_at
        or batch.bar_end != closed_minute_cutoff(now)
    ):
        raise EntryBlocked("stale_bar", "expected latest closed minute in the dated entry window")


def _run(
    ib: Any,
    lib: Any,
    account: str,
    journal: Journal,
    journal_path: Path,
    batch: PaperBatch | None,
    force_close: bool,
) -> dict:
    package, legs = _expected(journal)
    defaults = lib.Order()
    known = dict(journal.db.execute("SELECT ref,broker_id FROM acknowledged"))
    conflicts: set[tuple[str, str]] = set()
    execution_error: EntryBlocked | None = None
    verified = False

    def persist_conflicts() -> None:
        with journal.db:
            journal.db.executemany("INSERT OR IGNORE INTO disputed VALUES (?,?)", conflicts)

    def inspect(order_id: int | None, contract: Any, order: Any) -> None:
        changes = list(
            identified_conflicts(package, legs, known, order_id, contract, order, defaults)
        )
        if changes:
            conflicts.update(changes)
            if verified:
                persist_conflicts()

    def inspect_execution(contract: Any, ex: Any) -> None:
        nonlocal execution_error
        try:
            dispute = decoded_contract_dispute(
                package, legs, known, account, CLIENT_ID, contract, ex
            )
        except EntryBlocked as exc:
            execution_error = exc
            return
        if dispute:
            conflicts.add(dispute)
            execution_error = EntryBlocked("execution_mismatch", dispute[1])
            if verified:
                persist_conflicts()

    def check_terms() -> None:
        if execution_error:
            raise execution_error
        if conflicts:
            raise EntryBlocked(
                "order_mismatch", "; ".join(reason for _, reason in sorted(conflicts))
            )

    with inbound(ib, inspect, inspect_execution) as tap:
        ib.connect(
            "127.0.0.1",
            4002,
            clientId=CLIENT_ID,
            readonly=True,
            timeout=8,
            raiseSyncErrors=True,
        )
        if not ib.isConnected() or ib.managedAccounts() != [account]:
            raise EntryBlocked("paper_identity", "gateway did not identify the enrolled account")
        verified = True
        persist_conflicts()

        def reconcile() -> dict:
            snapshot = readback(ib, account, tap, package, legs, known, _now)
            check_terms()
            result = journal.reconcile(snapshot)
            known.update(journal.db.execute("SELECT ref,broker_id FROM acknowledged"))
            if result.problems:
                raise EntryBlocked("unreconciled", "incomplete or contradictory package readback")
            return {
                "mode": "ibkr_paper",
                "observed_legs": len(snapshot.orders),
                "orders": {order.leg.role: order.status for order in snapshot.orders},
                "quiescent": result.quiescent,
                "executions": len(snapshot.fills),
                "commission_cents": sum(fee.cents for fee in snapshot.fees),
                "evidence_admitted": False,
            }

        def send(contract: Any, fields: dict) -> None:
            check_terms()
            check_session(ib, account, tap)
            if fields["account"] != account:
                raise EntryBlocked("paper_identity", "order account differs from enrolled account")
            try:
                ib.placeOrder(contract, lib.Order(**fields))
            except Exception as exc:
                raise EntryBlocked(
                    "send_unknown", "paper submission outcome requires readback"
                ) from exc

        state = reconcile()
        if force_close:
            episode = journal.closeable_episode
            if package is None or episode is None:
                raise EntryBlocked("close_blocked", "no verified open episode with resting exits")
            leg = journal.force_close(episode)
            legs = (*legs, leg)
            fields = package.orders["F"]
            fields["orderId"] = ib.client.getReqId()
            fields["orderRef"] = leg.ref
            _persist(journal, package)
            send(lib.Contract(**package.contract), fields)
            state = reconcile()
        if batch is None:
            return state
        if legs:
            raise EntryBlocked("occupied", "attended paper experiment already has an intent")
        session = batch.session()
        _window(batch, session)
        close = int(batch.bar_end.timestamp())
        consume_decision(journal, journal_path, close, batch.model_dump_json())
        replies = {member: wire.encode() for member, wire in batch.replies.items()}
        selection = select_proposal(
            replies, batch.symbol, batch.bar_end.astimezone(UTC), offline_desk.MEMBERS
        )
        if selection is None:
            return {"mode": "ibkr_paper", "submitted": 0, "evidence_admitted": False}
        history = paper_qualification.account_history(account)
        mark = paper_qualification.qualify_history(
            journal,
            history,
            batch.trade_date,
            int(_now().timestamp()),
            opens_at=int(session.opens_at.timestamp()),
        )
        _, proposal = selection
        start = ib.client.getReqId()
        package = build_orders(
            proposal.episode,
            proposal.side,
            batch.trade_date,
            batch.closes_at,
            account=account,
            con_id=batch.con_id,
            expiry=batch.expiry,
            first_order_id=start,
        )
        # Reserve every wire ID before issuing additional requests on the same client.
        ib.client.updateReqId(start + 5)
        contract = lib.Contract(**package.contract)
        details = ib.reqContractDetails(contract)
        if (
            len(details) != 1
            or any(getattr(details[0].contract, k) != v for k, v in package.contract.items())
            or details[0].minTick != 0.25
        ):
            raise EntryBlocked("wrong_contract", "dated CME MES contract unconfirmed")
        reconcile()
        assert proposal.entry_ticks is not None
        parent = package.orders["P"]
        parent.update(
            lmtPrice=proposal.entry_ticks / 4,
            goodTillDate=session.entry_expiry.strftime("%Y%m%d %H:%M:%S UTC"),
        )
        requested = int(_now().timestamp())
        margin = paper_qualification.preview_margin(
            ib, contract, lib.Order(**(parent | {"whatIf": True, "transmit": True})), mark
        )
        reconcile()
        _window(batch, session)
        now = int(_now().timestamp())
        if not 0 <= now - requested <= offline_desk.MAX_MARK_AGE:
            raise EntryBlocked("paper_margin", "stale what-if margin")
        legs = stage_proposal(
            journal, proposal, session, batch.con_id, mark, now, margin_cents=margin
        )
        for leg in legs:
            fields = package.orders[leg.role]
            fields["orderRef"] = leg.ref
            if leg.price_ticks is not None:
                fields["auxPrice" if leg.role == "S" else "lmtPrice"] = leg.price_ticks / 4
        _persist(journal, package)
        stage_nontransmitting(
            ib,
            account,
            tap,
            journal,
            proposal.episode,
            package,
            legs,
            known,
            conflicts,
            send=partial(send, contract),
            check_window=lambda: _window(batch, session),
            check_terms=check_terms,
            clock=_now,
        )


def run_paper(proposal: Path | None, force_close: bool) -> dict:
    if proposal is not None and force_close:
        raise EntryBlocked("invalid_request", "choose one paper action")
    account = os.environ.get("ALGUA_IBKR_PAPER_ACCOUNT", "")
    if not re.fullmatch(r"DU[0-9]+", account):
        raise EntryBlocked("paper_identity", "enroll one exact DU paper account")
    batch = PaperBatch.model_validate_json(proposal.read_bytes()) if proposal else None
    lib = _library()
    journal_path = _journal_path(account).resolve()
    with paper_journal(journal_path, account) as journal:
        ib = lib.IB()
        ib.RequestTimeout = 8
        ib.RaiseRequestErrors = True
        try:
            return _run(ib, lib, account, journal, journal_path, batch, force_close)
        except (EntryBlocked, ValueError):
            raise
        except Exception as exc:
            raise EntryBlocked(
                "broker_unavailable", "paper request failed; reconcile intent"
            ) from exc
        finally:
            ib.disconnect()
