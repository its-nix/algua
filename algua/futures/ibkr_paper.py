"""Attended one-package MES paper adapter. Each send requires an explicit paper action."""

import json
import os
import re
from dataclasses import asdict
from datetime import UTC, date, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, PositiveInt

from algua.futures import paper_qualification
from algua.futures.ibkr_activity import decoded_contract_dispute
from algua.futures.ibkr_orders import Package, build_orders
from algua.futures.ibkr_readback import (
    CLIENT_ID,
    check_session,
    identified_conflicts,
    inbound,
    observe_staging,
    readback,
)
from algua.futures.journal import Journal, Leg, paper_journal
from algua.futures.market import MarketSession, MESContract, closed_minute_cutoff
from algua.futures.offline_desk import (
    MAX_MARK_AGE,
    EntryBlocked,
    reserve_bar,
    select_proposal,
    stage_proposal,
)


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


def _journal_path(account: str) -> Path:
    folder = Path.home() / ".algua" / "ibkr-paper"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return folder / (account + ".sqlite")


def _expected(journal: Journal) -> tuple[Package | None, tuple[Leg, ...]]:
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


def _persist(journal: Journal, package: Package) -> None:
    with journal.db:
        journal.db.execute(
            "UPDATE desk SET package=?",
            (json.dumps(asdict(package), default=lambda d: d.isoformat()),),
        )


def _run(
    ib: Any, lib: Any, account: str, journal: Journal, batch: PaperBatch | None, force_close: bool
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
        reserve_bar(journal, int(batch.bar_end.timestamp()))
        selection = select_proposal(
            {k: v.encode() for k, v in batch.replies.items()},
            batch.symbol,
            batch.bar_end.astimezone(UTC),
        )
        if selection is None:
            return {"mode": "ibkr_paper", "submitted": 0, "evidence_admitted": False}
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
        history = paper_qualification.account_history(account)
        mark = paper_qualification.qualify_history(
            journal,
            history,
            batch.trade_date,
            int(_now().timestamp()),
            opens_at=int(session.opens_at.timestamp()),
        )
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
        if not 0 <= now - requested <= MAX_MARK_AGE:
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
        staging_orders: dict[int, Leg] = {}
        staging_failure: EntryBlocked | None = None

        def inspect_staging(
            order_id: int, client: int, perm: int, parent_id: int, status: str
        ) -> None:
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
                staging_failure = EntryBlocked(
                    "paper_identity", "paper identity lost during staging"
                )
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
                    (f"ambiguous staging {proposal.episode}: {failure.code} ({failure})",),
                )

        tap.staging_status = inspect_staging
        try:
            for count, role in enumerate(("P", "S", "L"), start=1):
                fields = package.orders[role]
                if fields["transmit"] is not False:
                    raise EntryBlocked("staging_terms", "expected a nontransmitting leg")
                _window(batch, session)
                staging_orders[int(fields["orderId"])] = legs[count - 1]
                send(contract, fields)
                # placeOrder is synchronous locally. Let queued decoder callbacks run.
                ib.sleep(0)
                check_session(ib, account, tap)

                # Each bounded read pumps the event loop and compares decoder echoes
                # with the entire intended prefix before staging another child.
                if staging_failure:
                    raise staging_failure
                known.update(observe_staging(ib, account, tap, package, legs[:count], known, _now))
                if staging_failure:
                    raise staging_failure
                check_terms()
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


def run_paper(proposal: Path | None, force_close: bool) -> dict:
    if proposal is not None and force_close:
        raise EntryBlocked("invalid_request", "choose one paper action")
    account = os.environ.get("ALGUA_IBKR_PAPER_ACCOUNT", "")
    if not re.fullmatch(r"DU[0-9]+", account):
        raise EntryBlocked("paper_identity", "enroll one exact DU paper account")
    batch = PaperBatch.model_validate_json(proposal.read_bytes()) if proposal else None
    lib = _library()
    with paper_journal(_journal_path(account), account) as journal:
        ib = lib.IB()
        ib.RequestTimeout = 8
        ib.RaiseRequestErrors = True
        try:
            return _run(ib, lib, account, journal, batch, force_close)
        except (EntryBlocked, ValueError):
            raise
        except Exception as exc:
            raise EntryBlocked(
                "broker_unavailable", "paper request failed; reconcile intent"
            ) from exc
        finally:
            ib.disconnect()
