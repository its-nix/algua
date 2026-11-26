"""Pre-release callback and restart cases. All calls use the fake paper transport."""

import sqlite3
from copy import copy

import pytest

from tests.futures.test_ibkr_paper import desk as desk


@pytest.mark.parametrize(
    ("event", "code", "sent"),
    [
        ("queued_rejection", "broker_error", 2),
        ("late_rejection", "broker_error", 3),
        ("account_change", "paper_identity", 3),
        ("session_client_change", "paper_identity", 3),
        ("disconnect", "paper_identity", 3),
        ("timeout", "staging_timeout", 3),
        ("cache_only", "incomplete_readback", 3),
        ("no_ack", "staging_missing", 3),
        ("wrong_ref", "unexpected_order", 3),
        ("wrong_client", "order_mismatch", 3),
        ("changed_perm_id", "order_mismatch", 3),
        ("matching_delayed_echoes", "staging_unqualified", 3),
    ],
)
def test_staging_never_releases_or_retries(desk, event, code, sent):
    broker, invoke, submit = desk
    original_read = broker.reqAllOpenOrders

    queued = []
    original_place = broker.placeOrder

    def place(contract, order):
        original_place(contract, order)
        if event == "queued_rejection" and order.orderType == "STP":
            queued.append(
                lambda: broker.client.decoder.wrapper.error(order.orderId, 201, "rejected", "")
            )

    def pump(_):
        while queued:
            queued.pop(0)()

    def read():
        if len(broker.sent) < 3:
            return original_read()
        tap = broker.client.decoder.wrapper
        if event == "late_rejection":
            tap.error(broker.sent[1].orderId, 201, "rejected", "")
        if event == "timeout":
            raise TimeoutError()
        if event == "account_change":
            broker.accounts = ["DU9"]
        if event == "session_client_change":
            broker.client.clientId += 1
        if event == "disconnect":
            broker.connected = False
        if event == "changed_perm_id":
            broker.opens[0].order.permId += 1000
        if event == "no_ack":
            broker.opens.clear()
        if event != "cache_only":
            for trade in reversed(broker.opens):
                echo = copy(trade.order)
                if event == "wrong_ref":
                    echo.orderRef += "x"
                if event == "wrong_client":
                    echo.clientId += 1
                tap.openOrder(echo.orderId, trade.contract, echo, trade.orderStatus)
        tap.openOrderEnd()
        return broker.opens

    broker.placeOrder = place
    broker.sleep = pump
    broker.reqAllOpenOrders = read
    invoke(*submit, error=code)
    assert [order.orderRef[-1] for order in broker.sent] == list("PSL"[:sent])
    assert all(order.transmit is False for order in broker.sent)
    with sqlite3.connect(broker.db) as db:
        [(reason,)] = db.execute("SELECT reason FROM incidents")
        assert "ambiguous staging" in reason and code in reason
        assert db.execute("SELECT count(*) FROM legs").fetchone() == (4,)

    broker.client.clientId = 71
    broker.accounts = [broker.sent[0].account]
    broker.reqAllOpenOrders = original_read
    invoke(*submit, error="unreconciled")
    assert len(broker.sent) == sent
