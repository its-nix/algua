"""Compare decoded IBKR paper order terms with the journaled intention."""

from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from algua.futures.ibkr_orders import Fields, Package


def _same_time(echo: object, intended: str) -> bool:
    if not isinstance(echo, str):
        return False
    if echo == intended:
        return True
    if not echo or not intended:
        return False
    try:
        if len(echo) == 17 and echo[8] == "-":
            instant = datetime.strptime(echo, "%Y%m%d-%H:%M:%S").replace(tzinfo=UTC)
        else:
            day, clock, zone = echo.split()
            instant = datetime.strptime(day + clock, "%Y%m%d%H:%M:%S").replace(
                tzinfo=ZoneInfo(zone)
            )
            if instant.utcoffset() != instant.replace(fold=1).utcoffset():
                return False
        return instant.astimezone(UTC).strftime("%Y%m%d %H:%M:%S UTC") == intended
    except (ValueError, ZoneInfoNotFoundError):
        return False


# Compare the decoded modifiers with the pinned client's neutral order defaults.
_MISSING = object()
_MODIFIERS = (
    "conditions",
    "conditionsCancelOrder",
    "conditionsIgnoreRth",
    "algoStrategy",
    "modelCode",
    "algoParams",
    "activeStartTime",
    "activeStopTime",
    "autoCancelDate",
    "autoCancelParent",
    "adjustedOrderType",
    "triggerPrice",
    "adjustedStopPrice",
    "adjustedStopLimitPrice",
    "adjustedTrailingAmount",
    "adjustableTrailingUnit",
    "lmtPriceOffset",
    "trailStopPrice",
    "trailingPercent",
    "triggerMethod",
    "notHeld",
    "whatIf",
    "minQty",
    "allOrNone",
    "discretionaryAmt",
    "discretionaryUpToLimitPrice",
    "scalePriceIncrement",
    "scalePriceAdjustValue",
    "scalePriceAdjustInterval",
    "scaleTable",
    "hedgeType",
    "cashQty",
    "duration",
    "minTradeQty",
)


def conflicting_fields(
    package: Package, fields: Fields, contract: Any, order: Any, completed: bool, defaults: Any
) -> list[str]:
    ignored = {"transmit", "goodTillDate", "goodAfterTime"}
    if completed:
        ignored.update(("orderId", "parentId"))
    conflicts = [k for k, v in package.contract.items() if getattr(contract, k, None) != v]
    conflicts.extend(
        k for k, v in fields.items() if k not in ignored and getattr(order, k, None) != v
    )
    conflicts.extend(
        k
        for k in ("goodAfterTime", "goodTillDate")
        if not _same_time(getattr(order, k, None), str(fields.get(k, "")))
    )
    conflicts.extend(k for k in _MODIFIERS if getattr(order, k, _MISSING) != getattr(defaults, k))
    return conflicts
