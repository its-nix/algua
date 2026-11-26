"""Resolve returned IBKR executions and their actual commission reports to journal legs."""

from decimal import Decimal
from typing import Any

from algua.futures.ibkr_orders import Package
from algua.futures.journal import Fee, Fill, Leg
from algua.futures.offline_desk import EntryBlocked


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
    reports = {row.execution.execId: row.commissionReport for row in cached}
    if set(reports) != {row.execution.execId for row in rows}:
        raise EntryBlocked("incomplete_execution", "broker execution views disagree")
    for row in rows:
        ex = row.execution
        leg = legs.get(ex.orderRef)
        if (
            package is None
            or leg is None
            or ex.acctNumber != account
            or row.contract.conId != leg.contract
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
        ticks = Decimal(str(ex.price)) * 4
        if not ticks.is_finite() or ticks <= 0 or ticks != int(ticks):
            raise EntryBlocked("unexpected_execution", "invalid execution tick price")
        fills.append(Fill(ex.execId, leg.ref, int(ticks), int(ex.time.timestamp() * 1_000_000)))
        report = reports[ex.execId]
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
