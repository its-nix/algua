"""Account-wide readback for the attended one-package paper experiment."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from algua.futures.ibkr_activity import executions
from algua.futures.ibkr_order_terms import conflicting_fields
from algua.futures.ibkr_orders import Fields, Package
from algua.futures.journal import Leg, Order, Snapshot
from algua.futures.offline_desk import EntryBlocked

CLIENT_ID = 71


class Inbound:
    """Observe decoded order and execution terms before ib_async substitutes cached values."""

    def __init__(
        self,
        wrapper: Any,
        inspect: Callable[[int | None, Any, Any], None],
        inspect_execution: Callable[[Any, Any], None],
    ):
        self.inspect_execution = inspect_execution
        self.execution_ids: set[str] = set()
        self.inspect = inspect
        self.wrapper = wrapper
        self.rows: list[tuple[int, Any, Any, str]] = []
        self.staging_status: Callable[[int, int, int, int, str], None] | None = None
        self.ended = False
        self.fault: tuple[int, int] | None = None

    def __getattr__(self, name: str) -> Any:
        return getattr(self.wrapper, name)

    def execDetails(self, reqId: int, contract: Any, execution: Any) -> None:
        self.inspect_execution(contract, execution)
        self.execution_ids.add(execution.execId)
        self.wrapper.execDetails(reqId, contract, execution)

    def openOrder(self, orderId: int, contract: Any, order: Any, orderState: Any) -> None:
        self.inspect(orderId, contract, order)
        if self.staging_status:
            self.staging_status(
                orderId, order.clientId, order.permId, order.parentId, orderState.status
            )
        self.rows.append((orderId, contract, order, orderState.status))
        self.wrapper.openOrder(orderId, contract, order, orderState)

    def orderStatus(
        self,
        orderId: int,
        status: str,
        filled: float,
        remaining: float,
        avgFillPrice: float,
        permId: int,
        parentId: int,
        lastFillPrice: float,
        clientId: int,
        whyHeld: str,
        mktCapPrice: float = 0.0,
    ) -> None:
        if self.staging_status:
            self.staging_status(orderId, clientId, permId, parentId, status)
        self.wrapper.orderStatus(
            orderId,
            status,
            filled,
            remaining,
            avgFillPrice,
            permId,
            parentId,
            lastFillPrice,
            clientId,
            whyHeld,
            mktCapPrice,
        )

    def completedOrder(self, contract: Any, order: Any, orderState: Any) -> None:
        self.inspect(None, contract, order)
        self.wrapper.completedOrder(contract, order, orderState)

    def openOrderEnd(self) -> None:
        self.ended = True
        self.wrapper.openOrderEnd()

    def error(self, reqId: int, errorCode: int, *args: Any) -> None:
        # Farm connection notifications carry no order verdict. All other errors block.
        if errorCode not in {2104, 2106, 2158} and self.fault is None:
            self.fault = (reqId, errorCode)
        self.wrapper.error(reqId, errorCode, *args)


@contextmanager
def inbound(
    ib: Any,
    inspect: Callable[[int | None, Any, Any], None],
    inspect_execution: Callable[[Any, Any], None],
) -> Iterator[Inbound]:
    decoder = ib.client.decoder
    tap = Inbound(decoder.wrapper, inspect, inspect_execution)
    decoder.wrapper = tap
    try:
        yield tap
    finally:
        decoder.wrapper = tap.wrapper


def check_session(ib: Any, account: str, tap: Inbound) -> None:
    if not ib.isConnected() or ib.client.clientId != CLIENT_ID or ib.managedAccounts() != [account]:
        raise EntryBlocked("paper_identity", "single enrolled paper account no longer verified")
    if tap.fault is not None:
        req_id, code = tap.fault
        raise EntryBlocked("broker_error", f"paper gateway reported error {code} for ID {req_id}")


def identified_conflicts(
    package: Package | None,
    legs: tuple[Leg, ...],
    known: dict[str, str],
    order_id: int | None,
    contract: Any,
    order: Any,
    defaults: Any,
) -> Iterator[tuple[str, str]]:
    if package is None:
        return
    for leg in legs:
        fields = package.orders[leg.role]
        api_match = order.clientId == CLIENT_ID and order_id == fields["orderId"]
        perm_match = known.get(leg.ref) == str(order.permId)
        if not (api_match or perm_match):
            continue
        changed = conflicting_fields(package, fields, contract, order, order_id is None, defaults)
        if leg.ref in known and order.permId > 0 and not perm_match:
            changed.append("permId")
        if order_id is not None and not api_match:
            changed.extend(("clientId", "orderId"))
        if order_id is None:
            parent_perm = known.get(leg.parent) if leg.parent else "0"
            if parent_perm is not None and str(order.parentPermId) != parent_perm:
                changed.append("parentPermId")
        if changed:
            evidence = []
            for key in changed:
                source = contract if key in package.contract else order
                value = (
                    order_id
                    if key == "orderId" and order_id is not None
                    else getattr(source, key, "<missing>")
                )
                evidence.append(f"{key}={value!r}")
            yield leg.ref, f"paper order {order.permId} conflicts on {', '.join(evidence)}"


def _exit_eligible(
    leg: Leg, status: Any, state: str, perm_id: int, fields: Fields, now: datetime
) -> bool:
    # ib_async 2.1.0 OrderStatus uses 0.0 for an uncapped order.
    cap = getattr(status, "mktCapPrice", None)
    if (
        type(cap) not in (int, float)
        or cap != 0.0
        or status.status != state
        or status.permId != perm_id
        or status.clientId != CLIENT_ID
        or status.orderId != fields["orderId"]
        or status.parentId != fields["parentId"]
        or status.filled != 0
        or status.remaining != 1
    ):
        return False
    if leg.role == "T" and leg.release is not None and now.timestamp() < leg.release:
        return state == "PreSubmitted" and status.whyHeld == "time"
    return state == "Submitted" and status.whyHeld == ""


def readback(
    ib: Any,
    account: str,
    tap: Inbound,
    package: Package | None,
    legs: tuple[Leg, ...],
    known: dict[str, str],
    now: Callable[[], datetime],
) -> Snapshot:
    check_session(ib, account, tap)
    completed = ib.reqCompletedOrders(False)
    for trade in completed:
        tap.inspect(None, trade.contract, trade.order)
    rows = ib.reqExecutions()
    positions: dict[int, int] = {}
    for pos in ib.reqPositions():
        cid = pos.contract.conId
        if (
            pos.account != account
            or cid <= 0
            or cid in positions
            or pos.position != int(pos.position)
        ):
            raise EntryBlocked("unexpected_position", "ambiguous account position")
        positions[cid] = int(pos.position)
    tap.rows.clear()
    tap.ended = False
    trades = ib.reqAllOpenOrders()
    check_session(ib, account, tap)
    if not tap.ended or len(tap.rows) != len(trades):
        raise EntryBlocked("incomplete_readback", "missing complete broker open-order response")
    by_ref = {leg.ref: leg for leg in legs}
    observed = []
    permanent: dict[str, int] = {}
    # Completed-order messages carry permId and parentPermId instead of API client/order IDs.
    terminal = [(None, t.contract, t.order, t.orderStatus.status) for t in completed]
    all_rows = [*tap.rows, *terminal]
    ids = {o.orderRef: o.permId for _, _, o, _ in all_rows}
    open_trades = ib.openTrades()
    cached = {t.order.permId: t.orderStatus for t in open_trades}
    if len(cached) != len(open_trades):
        raise EntryBlocked("unreconciled", "duplicate open-order status identity")
    for order_id, _contract, order, state in all_rows:
        leg = by_ref.get(order.orderRef)
        if leg is None or package is None or leg.ref in permanent:
            raise EntryBlocked("unexpected_order", "unexpected or duplicate broker order")
        fields = package.orders[leg.role]
        if order_id is None:
            identity = known.get(leg.ref) == str(order.permId) and order.parentPermId == (
                ids.get(leg.parent) if leg.parent else 0
            )
            status = {"Filled": "filled", "Cancelled": "cancelled"}.get(state)
        else:
            identity = order.clientId == CLIENT_ID and order_id == fields["orderId"]
            status = {"Submitted": "working", "PreSubmitted": "working"}.get(state)
        if not identity or not status or order.permId <= 0 or order.permId in permanent.values():
            raise EntryBlocked("order_mismatch", "broker order identity, state or terms differ")
        if order_id is not None and positions.get(leg.contract) and leg.role in {"S", "L", "T"}:
            detail = cached.get(order.permId)
            if detail is None or not _exit_eligible(
                leg, detail, state, order.permId, fields, now()
            ):
                raise EntryBlocked(
                    "order_mismatch", f"unverified {leg.role} eligibility or remaining quantity"
                )
        permanent[leg.ref] = order.permId
        observed.append(Order(leg, status, str(order.permId)))
    # A live status update can arrive during any of the blocking reads.
    if set(cached) != {order.permId for _, _, order, _ in tap.rows} or any(
        detail.status not in {"Submitted", "PreSubmitted"} for detail in cached.values()
    ):
        raise EntryBlocked("unreconciled", "open-order state changed during readback")
    if {(p.account, p.contract.conId, p.position) for p in ib.positions() if p.position} != {
        (account, k, v) for k, v in positions.items() if v
    }:
        raise EntryBlocked("unreconciled", "positions changed during readback")
    fills, fees = executions(rows, ib.fills(), account, package, by_ref, permanent, CLIENT_ID)
    if tap.execution_ids != {fill.execution for fill in fills}:
        raise EntryBlocked("incomplete_execution", "decoded and reconciled executions disagree")
    return Snapshot(account, True, positions, tuple(observed), fills, fees)


def observe_staging(
    ib: Any,
    account: str,
    tap: Inbound,
    package: Package,
    prefix: tuple[Leg, ...],
    known: dict[str, str],
    now: Callable[[], datetime],
) -> dict[str, str]:
    """Correlate the sent prefix. Matching echoes alone cannot authorize release."""
    snapshot = readback(ib, account, tap, package, prefix, known, now)
    if snapshot.fills or any(snapshot.positions.values()):
        raise EntryBlocked("staging_exposure", "account activity before release")
    observed = {}
    for order in snapshot.orders:
        ref = order.leg.ref
        if not order.broker_id or (ref in known and order.broker_id != known[ref]):
            raise EntryBlocked(
                "order_mismatch", "broker identity missing or changed during staging"
            )
        if order.status != "working":
            raise EntryBlocked("staging_terminal", "terminal order before release")
        observed[ref] = order.broker_id
    if observed.keys() != {leg.ref for leg in prefix}:
        raise EntryBlocked("staging_missing", "missing broker echoes for intended legs")
    return observed
