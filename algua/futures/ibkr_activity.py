"""Resolve returned IBKR executions and their actual commission reports to journal legs."""

from decimal import Decimal
from typing import Any

from algua.futures.ibkr_orders import Package
from algua.futures.journal import Fee, Fill, Leg
from algua.futures.market import mes_price_ticks
from algua.futures.offline_desk import EntryBlocked


def decoded_contract_dispute(
    package: Package | None,
    legs: tuple[Leg, ...],
    known: dict[str, str],
    account: str,
    client_id: int,
    contract: Any,
    ex: Any,
) -> tuple[str, str] | None:
    """Return an attributable dispute, or refuse evidence with uncertain identity."""
    leg = next((leg for leg in legs if leg.ref == ex.orderRef), None)
    if (
        package is None
        or leg is None
        or ex.acctNumber != account
        or ex.clientId != client_id
        or ex.orderId != package.orders[leg.role]["orderId"]
        or ex.permId <= 0
        or known.get(leg.ref, str(ex.permId)) != str(ex.permId)
        or any(ref != leg.ref and perm == str(ex.permId) for ref, perm in known.items())
        or not ex.execId
    ):
        raise EntryBlocked("incomplete_execution", "unidentified decoded execution")
    changed = []
    missing = False
    for field, intended in package.contract.items():
        value = getattr(contract, field, None)
        if value in (None, "", 0):
            missing = True
        elif value != intended:
            changed.append(f"{field}={value!r}")
    if changed:
        return leg.ref, f"execution {ex.execId!r} conflicts on {', '.join(changed)}"
    if missing:
        raise EntryBlocked("incomplete_execution", "incomplete decoded execution contract")
    return None


def _same_execution(left: Any, right: Any) -> bool:
    # ib_async Execution is a value dataclass. Contract equality only checks conId.
    return left.execution == right.execution and vars(left.contract) == vars(right.contract)


def _by_execution(rows: list[Any]) -> dict[str, Any]:
    indexed: dict[str, Any] = {}
    for row in rows:
        previous = indexed.setdefault(row.execution.execId, row)
        if not _same_execution(previous, row) or previous.commissionReport != row.commissionReport:
            raise EntryBlocked("incomplete_execution", "conflicting duplicate execution")
    return indexed


def executions(
    rows: list[Any],
    cached: list[Any],
    account: str,
    package: Package | None,
    legs: dict[str, Leg],
    permanent: dict[str, int],
    client_id: int,
) -> tuple[tuple[Fill, ...], tuple[Fee, ...]]:
    fills = []
    fees = []
    requested = _by_execution(rows)
    observed = _by_execution(cached)
    if requested.keys() != observed.keys():
        raise EntryBlocked("incomplete_execution", "broker execution views disagree")
    filled_legs: set[str] = set()
    for exec_id, row in requested.items():
        if not _same_execution(row, observed[exec_id]):
            raise EntryBlocked("incomplete_execution", "broker execution terms disagree")
        ex = row.execution
        leg = legs.get(ex.orderRef)
        if (
            package is None
            or leg is None
            or ex.acctNumber != account
            or row.contract.conId != leg.contract
            or any(getattr(row.contract, k) != v for k, v in package.contract.items())
            or ex.pendingPriceRevision
            or leg.ref in filled_legs
            or ex.clientId != client_id
            or ex.orderId != package.orders[leg.role]["orderId"]
            or ex.permId != permanent.get(leg.ref)
            or ex.side != ("BOT" if leg.side == 1 else "SLD")
            or ex.shares != 1
            or ex.cumQty != 1
            or not ex.execId
            or ex.time.utcoffset() is None
        ):
            raise EntryBlocked("unexpected_execution", "execution does not match an identified leg")
        price = Decimal(str(ex.price))
        try:
            ticks = mes_price_ticks(price)
        except ValueError:
            ticks = 0  # off-tick or non-finite: rejected below with the same reason
        if ticks <= 0:
            raise EntryBlocked("unexpected_execution", "invalid execution tick price")
        if leg.role in {"P", "L"} and (
            leg.price_ticks is None or (ticks - leg.price_ticks) * leg.side > 0
        ):
            raise EntryBlocked("unexpected_execution", "execution price violates leg limit")
        filled_legs.add(leg.ref)
        fills.append(Fill(ex.execId, leg.ref, ticks, int(ex.time.timestamp() * 1_000_000)))
        report = observed[exec_id].commissionReport
        # A fresh reqExecutions row may have an empty report until the cache is joined.
        if row.commissionReport.execId and row.commissionReport != report:
            raise EntryBlocked("incomplete_commission", "broker commission reports disagree")
        cents = Decimal(str(report.commission)) * 100
        if (
            report.execId != ex.execId
            or report.currency != "USD"
            or not cents.is_finite()
            or cents != int(cents)
            or not 0 <= cents < 2**63
        ):
            raise EntryBlocked(
                "incomplete_commission", "final USD execution commission unavailable"
            )
        fees.append(Fee(ex.execId, int(cents)))
    return tuple(fills), tuple(fees)
