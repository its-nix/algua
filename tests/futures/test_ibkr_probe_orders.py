from datetime import UTC, date, datetime

import pytest

from scripts.ibkr_probe.orders import build_orders


def package(side="long", **changes):
    args = dict(
        episode="p04-executor-down",
        side=side,
        session=date(2026, 12, 1),
        published_close=datetime(2026, 12, 1, 22, tzinfo=UTC),
        account="probe",
        con_id=123,
        expiry=date(2026, 12, 18),
        first_order_id=71,
    )
    return build_orders(**(args | changes))


@pytest.mark.parametrize(
    "side,entry,exit_side,stop,target",
    [
        ("long", "BUY", "SELL", 5995, 6010),
        ("short", "SELL", "BUY", 6005, 5990),
    ],
)
def test_order_family(side, entry, exit_side, stop, target):
    p = package(side)
    orders = p.orders
    assert tuple(orders) == ("P", "S", "L", "T", "F")
    assert p.contract == {
        "conId": 123,
        "secType": "FUT",
        "symbol": "MES",
        "exchange": "CME",
        "currency": "USD",
        "lastTradeDateOrContractMonth": "20261218",
        "multiplier": "5",
    }
    assert len({o["orderRef"] for o in orders.values()}) == 5
    assert {o["orderId"] for o in orders.values()} == set(range(71, 76))
    assert all(o["account"] == "probe" and o["totalQuantity"] == 1 for o in orders.values())
    parent = orders["P"]
    assert (parent["action"], parent["orderType"], parent["lmtPrice"]) == (entry, "LMT", 6000)
    assert (parent["parentId"], parent["ocaType"], parent["ocaGroup"]) == (0, 0, "")
    assert (parent["tif"], parent["goodTillDate"]) == ("GTD", "20261201 21:00:00 UTC")
    assert [o["transmit"] for o in orders.values()] == [False, False, False, True, True]
    for role in "SLTF":
        o = orders[role]
        assert o["parentId"] == (0 if role == "F" else parent["orderId"])
        assert (o["action"], o["ocaType"], o["ocaGroup"]) == (exit_side, 1, orders["S"]["ocaGroup"])
        assert o["tif"] == "GTC" and o["outsideRth"]
    assert (
        orders["S"]["ocaGroup"]
        and orders["S"]["ocaGroup"] != package(episode="other-episode").orders["S"]["ocaGroup"]
    )
    assert (orders["S"]["orderType"], orders["S"]["auxPrice"]) == ("STP", stop)
    assert (orders["L"]["orderType"], orders["L"]["lmtPrice"]) == ("LMT", target)
    assert (orders["T"]["orderType"], orders["T"]["goodAfterTime"]) == (
        "MKT",
        "20261201 20:55:00 UTC",
    )
    assert orders["F"]["orderType"] == "MKT" and not orders["F"].get("goodAfterTime")


@pytest.mark.parametrize(
    "close,hour",
    [
        (datetime(2026, 7, 7, 21, tzinfo=UTC), 20),
        (datetime(2026, 12, 1, 22, tzinfo=UTC), 21),
        (datetime(2026, 11, 27, 18, tzinfo=UTC), 18),
    ],
)
def test_release_uses_dated_exchange_close(close, hour):
    p = package(session=close.date(), published_close=close)
    assert p.deadline == close.replace(hour=hour)
    assert p.release == close.replace(hour=hour - 1, minute=55)


@pytest.mark.parametrize(
    "changes",
    [
        {"published_close": datetime(2026, 12, 1, 22)},
        {"published_close": datetime(2026, 12, 2, 22, tzinfo=UTC)},
        {"expiry": date(2026, 11, 1)},
        {"side": "BUY"},
        {"con_id": 0},
        {"con_id": True},
        {"episode": " "},
        {"account": ""},
        {"first_order_id": -1},
    ],
)
def test_invalid_fixture_refused(changes):
    with pytest.raises(ValueError):
        package(**changes)
