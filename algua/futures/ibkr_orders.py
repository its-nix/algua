"""Order intentions for a one-MES experiment. Values describe terms, never acknowledgements."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from algua.futures.market import MES_MULTIPLIER

type Fields = dict[str, str | int | float | bool]


@dataclass(frozen=True)
class Package:
    """Data-only kwargs for ib_async.Contract and Order, with F reserved for a later request."""

    contract: Fields
    orders: dict[str, Fields]
    deadline: datetime
    release: datetime


def build_orders(
    episode: str,
    side: str,
    session: date,
    published_close: datetime,
    *,
    account: str,
    con_id: int,
    expiry: date,
    first_order_id: int = 1,
) -> Package:
    """Build P/S/L/T and a separate F template for a uniquely named offline episode.

    The caller supplies the dated close including early sessions. The account field is
    an alias for replay. Neither that alias nor local order terms verify a broker session.
    """
    if not episode.strip() or not account.strip():
        raise ValueError("episode and account alias are required")
    if side not in ("long", "short"):
        raise ValueError("side must be long or short")
    if type(con_id) is not int or con_id <= 0 or expiry < session:
        raise ValueError("expected a dated, unexpired MES contract with a positive conId")
    if type(first_order_id) is not int or not 1 <= first_order_id <= 2**31 - 5:
        raise ValueError("expected five positive IB order IDs")
    chicago = ZoneInfo("America/Chicago")
    if published_close.utcoffset() is None or published_close.astimezone(chicago).date() != session:
        raise ValueError("published close must identify an instant on the Chicago session date")
    if published_close.microsecond:
        raise ValueError("IB timestamps require a whole-second close")
    deadline = min(
        datetime.combine(session, time(15), chicago).astimezone(UTC),
        published_close.astimezone(UTC),
    )
    release = deadline - timedelta(minutes=5)
    contract: Fields = {
        "conId": con_id,
        "secType": "FUT",
        "symbol": "MES",
        "exchange": "CME",
        "currency": "USD",
        "lastTradeDateOrContractMonth": expiry.strftime("%Y%m%d"),
        "multiplier": str(MES_MULTIPLIER),
    }

    orders: dict[str, Fields] = {}
    for offset, role in enumerate(("P", "S", "L", "T", "F")):
        parent = role == "P"
        orders[role] = {
            "orderId": first_order_id + offset,
            "orderRef": f"{episode}:{role}",
            "account": account,
            "action": "BUY" if parent == (side == "long") else "SELL",
            "totalQuantity": 1,
            "parentId": first_order_id if role in ("S", "L", "T") else 0,
            "ocaGroup": "" if parent else f"probe-{episode}",
            "ocaType": 0 if parent else 1,
            "transmit": role in ("T", "F"),
            "tif": "GTD" if parent else "GTC",
            "outsideRth": True,
        }
    stamp = "%Y%m%d %H:%M:%S UTC"
    orders["P"].update(orderType="LMT", lmtPrice=6000.0, goodTillDate=deadline.strftime(stamp))
    orders["S"].update(orderType="STP", auxPrice=5995.0 if side == "long" else 6005.0)
    orders["L"].update(orderType="LMT", lmtPrice=6010.0 if side == "long" else 5990.0)
    orders["T"].update(orderType="MKT", goodAfterTime=release.strftime(stamp))
    orders["F"].update(orderType="MKT")
    return Package(contract, orders, deadline, release)
