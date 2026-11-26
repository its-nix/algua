"""Hard-stop the attended adapter. Only the fake Gateway's wire records cross processes."""

import json
import multiprocessing
import os
import sqlite3
from contextlib import closing

import pytest

from tests.futures.test_ibkr_paper import desk as desk
from tests.futures.test_ibkr_paper import fake_desk


def _interrupt(folder, phase, pipe):
    with pytest.MonkeyPatch.context() as patch:
        broker, invoke, submit = fake_desk(folder, patch)
        place = broker.placeOrder
        read = broker.reqAllOpenOrders

        def crash():
            pipe.send(broker.opens)
            os._exit(75)  # No adapter disconnect, lock release or SQLite cleanup in Python.

        def send(contract, order):
            if phase == "before_parent" or (phase == "after_parent_ack" and broker.sent):
                crash()
            place(contract, order)
            if phase == "during_stop" and order.orderType == "STP":
                crash()  # Gateway accepted S, but placeOrder has not returned.

        def open_orders():
            if phase == "awaiting_limit_ack" and len(broker.sent) == 3:
                crash()
            return read()

        broker.placeOrder = send
        broker.reqAllOpenOrders = open_orders
        if phase == "after_staging_refusal":
            broker.disconnect = crash
        invoke(*submit)


@pytest.mark.parametrize(
    ("phase", "sent", "acknowledged"),
    [
        ("before_parent", "", ""),
        ("after_parent_ack", "P", "P"),
        ("during_stop", "PS", "P"),
        ("awaiting_limit_ack", "PSL", "PS"),
        ("after_staging_refusal", "PSL", "PSL"),
    ],
)
def test_adapter_crash_and_late_readback(tmp_path, desk, phase, sent, acknowledged):
    ctx = multiprocessing.get_context("spawn")
    rx, tx = ctx.Pipe(duplex=False)
    with rx, tx:
        proc = ctx.Process(target=_interrupt, args=(tmp_path, phase, tx))
        proc.start()
        tx.close()
        try:
            assert rx.poll(30), "adapter did not reach the staged send"
            wire = rx.recv()
            proc.join(10)
            assert proc.exitcode == 75
        finally:
            if proc.is_alive():
                proc.kill()
                proc.join()

    broker, invoke, submit = desk
    assert "".join(t.order.orderRef[-1] for t in wire) == sent
    assert all(t.order.transmit is False for t in wire)
    bindings = {t.order.orderRef: str(t.order.permId) for t in wire}
    with closing(sqlite3.connect(broker.db)) as db:
        legs = dict(db.execute("SELECT role, ref FROM legs"))
        package = json.loads(db.execute("SELECT package FROM desk").fetchone()[0])
        assert set(legs) == set("PSLT")
        assert all(package["orders"][role]["orderRef"] == ref for role, ref in legs.items())

        def observed():
            return dict(db.execute("SELECT ref, broker_id FROM acknowledged"))

        assert observed() == {legs[r]: bindings[legs[r]] for r in acknowledged}
        incidents = db.execute("SELECT reason FROM incidents").fetchall()
        if phase == "after_staging_refusal":
            assert len(incidents) == 1 and "staging_unqualified" in incidents[0][0]
        else:
            assert incidents == []
        # Empty account-wide readback cannot clear the intent or authorize a retry.
        invoke(error="unreconciled")
        invoke(*submit, error="unreconciled")
        invoke("--force-close", error="unreconciled")

        broker.opens = wire  # Delayed echoes from the original attempt.
        if phase == "after_parent_ack":
            # The first echo after loss of the session contradicts the pre-crash ID.
            wire[0].order.permId += 1000
            invoke(error="order_mismatch")
            assert observed() == bindings
            wire[0].order.permId -= 1000
            assert db.execute("SELECT ref FROM disputed").fetchall() == [(legs["P"],)]
        invoke(error="unreconciled")
        assert observed() == bindings
        invoke(*submit, error="unreconciled")
        invoke("--force-close", error="unreconciled")
        assert dict(db.execute("SELECT role, ref FROM legs")) == legs
        assert not db.execute("SELECT 1 FROM terminal").fetchall()
        assert not broker.sent
