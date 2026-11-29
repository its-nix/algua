"""Exercise the installed command tree with a disconnected transport double."""

import asyncio
import json
import sqlite3
from contextlib import closing
from copy import copy, deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from typer.testing import CliRunner

from algua.cli.main import app
from algua.futures import ibkr_paper, paper_qualification
from algua.futures.account import AccountMark
from algua.futures.synthetic_worker import fixture_reply

NOW = datetime(2026, 3, 16, 15, 31, 10, tzinfo=UTC)
ACCOUNT = "DU123456"


class FakeSession:
    def __init__(self, db):
        self.db = db
        self.accounts = [ACCOUNT]
        self.connected = False
        self.opens = []
        self.done = []
        self.executions = []
        self.cached = None
        self.position_rows = []
        self.sent = []
        self.expected_action = "BUY"
        self.next_id = 51
        self.fault = None
        self.wrapper = NS(
            execDetails=lambda *args: None,
            openOrder=lambda *args: None,
            openOrderEnd=lambda: None,
            orderStatus=lambda *args: None,
            error=lambda *args: None,
        )
        self.client = NS(
            clientId=71,
            decoder=NS(wrapper=self.wrapper),
            getReqId=self.get_id,
            updateReqId=self.reserve,
        )

    def get_id(self):
        self.next_id += 1
        return self.next_id

    def reserve(self, limit):
        self.next_id = max(limit, self.next_id)

    def connect(self, host, port, **kwargs):
        assert (host, port, kwargs["clientId"], kwargs["readonly"]) == ("127.0.0.1", 4002, 71, True)
        self.connected = True

    def sleep(self, seconds):
        assert seconds == 0

    def disconnect(self):
        self.connected = False

    def isConnected(self):
        return self.connected

    def managedAccounts(self):
        return self.accounts

    def reqContractDetails(self, contract):
        return [NS(contract=contract, minTick=0.25)]

    def whatIfOrder(self, contract, order):
        assert contract.conId == 998877 and order.account == ACCOUNT
        assert (order.lmtPrice, order.action, order.totalQuantity) == (
            6001.25,
            self.expected_action,
            1,
        )
        return NS(
            warningText="",
            initMarginAfter="3100",
            maintMarginAfter="2900",
            equityWithLoanAfter="20000",
        )

    def reqPositions(self):
        return self.position_rows

    positions = reqPositions

    def reqExecutions(self):
        for row in self.executions:
            self.client.decoder.wrapper.execDetails(75, row.contract, row.execution)
        return self.executions

    def fills(self):
        return self.executions if self.cached is None else self.cached

    def reqCompletedOrders(self, apiOnly):
        assert apiOnly is False
        return self.done

    def openTrades(self):
        return self.opens

    def reqAllOpenOrders(self):
        tap = self.client.decoder.wrapper
        for trade in self.opens:
            echo = copy(trade.order)
            if echo.goodAfterTime:
                echo.goodAfterTime = echo.goodAfterTime.replace(" UTC", "").replace(" ", "-")
            if self.fault == "oca" and echo.ocaGroup:
                echo.ocaType = 2  # Local Trade still carries the intended value.
            tap.openOrder(echo.orderId, trade.contract, echo, trade.orderStatus)
        if self.fault != "incomplete":
            tap.openOrderEnd()
        return self.opens

    def placeOrder(self, contract, order):
        with closing(sqlite3.connect(self.db)) as check:
            assert check.execute("SELECT ref FROM legs WHERE ref=?", (order.orderRef,)).fetchone()
            saved = json.loads(check.execute("SELECT package FROM desk").fetchone()[0])
            assert saved["orders"][order.orderRef[-1]]["orderId"] == order.orderId
        self.sent.append(order)
        if self.fault == "partial" and len(self.sent) == 2:
            raise ConnectionError()
        if self.fault == "identity_loss":
            self.accounts.clear()
        order.clientId = 71
        order.permId = 100 + order.orderId
        detail = NS(
            status="PreSubmitted",
            remaining=1,
            filled=0,
            whyHeld="",
            mktCapPrice=0.0,
            permId=order.permId,
            clientId=order.clientId,
            orderId=order.orderId,
            parentId=order.parentId,
        )
        self.opens.append(NS(contract=contract, order=order, orderStatus=detail))
        return object()  # No evidence is available through the send return.

    def fill_entry(self):
        parent = self.opens.pop(0)
        parent.orderStatus.status = "Filled"
        parent.order.parentPermId = 0
        self.done.append(parent)
        timer = self.opens[-1].orderStatus
        timer.status, timer.whyHeld = "PreSubmitted", "time"
        long = parent.order.action == "BUY"
        self.position_rows = [
            NS(account=ACCOUNT, contract=parent.contract, position=1 if long else -1)
        ]
        self.executions = [
            NS(
                contract=parent.contract,
                execution=NS(
                    execId="entry",
                    orderRef=parent.order.orderRef,
                    acctNumber=ACCOUNT,
                    clientId=71,
                    orderId=parent.order.orderId,
                    permId=parent.order.permId,
                    side="BOT" if long else "SLD",
                    pendingPriceRevision=False,
                    shares=1,
                    cumQty=1,
                    time=NOW,
                    price=6001.25,
                ),
                commissionReport=NS(execId="entry", currency="USD", commission=0.6),
            )
        ]


@pytest.fixture
def desk(tmp_path, monkeypatch):
    return fake_desk(tmp_path, monkeypatch)


def fake_desk(tmp_path, monkeypatch):
    path = tmp_path / "desk.sqlite"
    broker = FakeSession(path)

    def order(**fields):
        return NS(
            **(
                {
                    "goodAfterTime": "",
                    "goodTillDate": "",
                    "conditions": [],
                    "algoStrategy": "",
                    "modelCode": "",
                    "conditionsCancelOrder": False,
                    "conditionsIgnoreRth": False,
                    "algoParams": [],
                    "activeStartTime": "",
                    "activeStopTime": "",
                    "autoCancelDate": "",
                    "autoCancelParent": False,
                    "adjustedOrderType": "",
                    "triggerPrice": None,
                    "adjustedStopPrice": None,
                    "adjustedStopLimitPrice": None,
                    "adjustedTrailingAmount": None,
                    "adjustableTrailingUnit": 0,
                    "lmtPriceOffset": None,
                    "trailStopPrice": None,
                    "trailingPercent": None,
                    "triggerMethod": 0,
                    "notHeld": False,
                    "whatIf": False,
                    "minQty": None,
                    "allOrNone": False,
                    "discretionaryAmt": 0,
                    "discretionaryUpToLimitPrice": False,
                    "scalePriceIncrement": None,
                    "scalePriceAdjustValue": None,
                    "scalePriceAdjustInterval": None,
                    "scaleTable": "",
                    "hedgeType": "",
                    "cashQty": None,
                    "duration": None,
                    "minTradeQty": None,
                }
                | fields
            )
        )

    lib = NS(IB=lambda: broker, Contract=NS, Order=order)
    monkeypatch.setattr(ibkr_paper, "_library", lambda: lib)
    monkeypatch.setattr(ibkr_paper, "_journal_path", lambda account: path)
    monkeypatch.setattr(ibkr_paper, "_now", lambda: NOW)
    monkeypatch.setenv("ALGUA_IBKR_PAPER_ACCOUNT", ACCOUNT)
    at = int(NOW.timestamp())
    opening = int(datetime.fromisoformat("2026-03-15T22:00:00Z").timestamp())
    history = paper_qualification.AccountHistory(
        ACCOUNT,
        "USD",
        opening,
        at,
        at,
        2,
        ((NOW.date(), opening),),
        (
            AccountMark(NOW.date(), opening, 2_000_000, 0, 0),
            AccountMark(NOW.date(), at, 2_000_000, 0, 0),
        ),
    )
    monkeypatch.setattr(paper_qualification, "account_history", lambda account: history)
    end = NOW.replace(second=0).isoformat()
    batch = dict(
        con_id=998877,
        symbol="MESM2026",
        expiry="2026-06-18",
        roll_date="2026-06-15",
        trade_date="2026-03-16",
        opens_at="2026-03-15T22:00:00Z",
        closes_at="2026-03-16T21:00:00Z",
        bar_end=end,
        replies={
            m: json.dumps(fixture_reply(m, m + "/" + end, "MESM2026", 24005))
            for m in ("primary", "secondary")
        },
    )
    proposal = tmp_path / "proposal.json"
    proposal.write_text(json.dumps(batch))

    def invoke(*flags, error=None):
        result = CliRunner().invoke(app, ["futures", "ibkr-paper", *flags])
        parsed = json.loads(result.stdout)
        assert result.exit_code == int(bool(error)), parsed
        if error:
            assert parsed["code"] == error and parsed["retryable"] is False
        assert not broker.connected and broker.client.decoder.wrapper is broker.wrapper
        return parsed

    return broker, invoke, ["--proposal", str(proposal)]


def released_package(desk, monkeypatch):
    """Reconstruct the previous adapter's released package for recovery tests."""
    broker, invoke, submit = desk
    persist = ibkr_paper._persist
    lib = ibkr_paper._library()

    def seed(journal, package):
        persist(journal, package)
        for role in "PSLT":
            broker.placeOrder(lib.Contract(**package.contract), lib.Order(**package.orders[role]))
        for trade in broker.opens:
            trade.orderStatus.status = "Submitted"
        raise ibkr_paper.EntryBlocked("seeded", "historical fixture committed")

    with monkeypatch.context() as patch:
        patch.setattr(ibkr_paper, "_persist", seed)
        invoke(*submit, error="seeded")
    return invoke()


def test_released_package_readback_and_reconcile(desk, monkeypatch):
    broker, invoke, submit = desk
    assert invoke()["observed_legs"] == 0
    assert released_package(desk, monkeypatch)["observed_legs"] == 4
    parent, stop, target, timer = broker.sent
    assert [o.transmit for o in broker.sent] == [False, False, False, True]
    assert [o.orderType for o in broker.sent] == ["LMT", "STP", "LMT", "MKT"]
    assert (parent.lmtPrice, stop.auxPrice, target.lmtPrice) == (6001.25, 5997.25, 6005.25)
    assert parent.goodTillDate == "20260316 19:50:00 UTC"
    assert timer.goodAfterTime == "20260316 19:55:00 UTC"
    assert all(o.account == ACCOUNT and o.totalQuantity == 1 for o in broker.sent)
    assert parent.ocaGroup == "" and all(
        o.parentId == parent.orderId and o.ocaType == 1 for o in (stop, target, timer)
    )
    assert invoke()["observed_legs"] == 4
    invoke(*submit, error="occupied")
    invoke("--force-close", error="close_blocked")
    broker.fill_entry()
    assert invoke("--force-close")["observed_legs"] == 5
    f = broker.sent[-1]
    assert (f.orderType, f.parentId, f.ocaGroup, f.ocaType, f.action, f.transmit) == (
        "MKT",
        0,
        stop.ocaGroup,
        1,
        "SELL",
        True,
    )
    invoke("--force-close", error="close_blocked")
    assert len(broker.sent) == 5
    with closing(sqlite3.connect(broker.db)) as check:
        assert check.execute("SELECT execution,cents FROM fees").fetchall() == [("entry", 60)]


@pytest.mark.parametrize("accounts", [[], ["U123456"], ["DU9"], [ACCOUNT, "U1"]])
def test_identity_before_any_send(desk, accounts):
    broker, invoke, submit = desk
    broker.accounts = accounts
    invoke(*submit, error="paper_identity")
    assert broker.sent == []


@pytest.mark.parametrize(
    ("fault", "expected", "sent"),
    [
        ("identity_loss", "paper_identity", 1),
        ("oca", "order_mismatch", 2),
        ("incomplete", "incomplete_readback", 0),
        ("partial", "send_unknown", 2),
    ],
)
def test_fault_blocks_and_uncertain_send_never_retries(desk, fault, expected, sent):
    broker, invoke, submit = desk
    broker.fault = fault
    invoke(*submit, error=expected)
    assert len(broker.sent) == sent
    if fault == "partial":
        broker.fault = None
        invoke(*submit, error="unreconciled")
        assert len(broker.sent) == sent


@pytest.mark.parametrize(
    ("fault", "code"),
    [
        ("pending", "order_mismatch"),
        ("missing", "unreconciled"),
        ("fee", "incomplete_commission"),
        ("execution", "unexpected_execution"),
        ("position", "unreconciled"),
    ],
)
def test_force_close_requires_complete_account_wide_evidence(desk, fault, code, monkeypatch):
    broker, invoke, submit = desk
    released_package(desk, monkeypatch)
    broker.fill_entry()
    if fault == "pending":
        broker.opens[0].orderStatus.status = "PendingCancel"
    if fault == "missing":
        broker.opens.pop()
    if fault == "fee":
        broker.executions[0].commissionReport.execId = ""
    if fault == "execution":
        broker.executions[0].execution.permId += 1
    if fault == "position":
        broker.position_rows.append(NS(account=ACCOUNT, contract=NS(conId=42), position=1))
    invoke("--force-close", error=code)
    assert len(broker.sent) == 4


def test_uncorrelated_terminal_leg_blocks_close(desk, monkeypatch):
    broker, invoke, submit = desk
    released_package(desk, monkeypatch)
    broker.fill_entry()
    broker.done[0].order.permId += 1
    invoke("--force-close", error="order_mismatch")
    assert len(broker.sent) == 4


def test_real_order_and_contract_types_with_fake_gateway(desk, monkeypatch):
    lib = pytest.importorskip("ib_async")
    broker, invoke, submit = desk
    monkeypatch.setattr(lib, "IB", lambda: broker)
    monkeypatch.setattr(ibkr_paper, "_library", lambda: lib)
    assert lib.OrderStatus().mktCapPrice == 0.0 and lib.Order().modelCode == ""
    assert released_package(desk, monkeypatch)["orders"] == dict.fromkeys("PSLT", "working")
    assert all(isinstance(row.contract, lib.Contract) for row in broker.opens)
    assert all(isinstance(order, lib.Order) for order in broker.sent)
    broker.fill_entry()
    row = broker.executions[0]
    row.execution = lib.Execution(**vars(row.execution))
    broker.cached = [deepcopy(row)]
    row.commissionReport = lib.CommissionReport()
    assert invoke()["executions"] == 1
    broker.cached[0].contract.multiplier = "50"
    invoke("--force-close", error="incomplete_execution")
    assert len(broker.sent) == 4


def test_terminal_history_and_fees_survive_restart(desk, monkeypatch):
    broker, invoke, submit = desk
    released_package(desk, monkeypatch)
    broker.fill_entry()
    invoke()  # Journal the entry fill and its fee.
    parent = broker.done[0]
    for item in broker.opens:
        stop = item.order.orderType == "STP"
        item.orderStatus.status = "Filled" if stop else "Cancelled"
        item.order.parentPermId = parent.order.permId
        broker.done.append(item)
        if stop:
            ex = copy(broker.executions[0].execution)
            ex.execId, ex.orderRef, ex.permId = "stop", item.order.orderRef, item.order.permId
            ex.orderId, ex.side, ex.time = item.order.orderId, "SLD", NOW.replace(second=20)
            broker.executions.append(
                NS(
                    contract=item.contract,
                    execution=ex,
                    commissionReport=NS(execId="stop", currency="USD", commission=0.65),
                )
            )
    broker.opens.clear()
    broker.position_rows.clear()
    for _ in range(2):
        state = invoke()
        assert state["orders"] == {"P": "filled", "S": "filled", "L": "cancelled", "T": "cancelled"}
        assert state["quiescent"] and state["executions"] == 2 and state["commission_cents"] == 125
    invoke("--force-close", error="close_blocked")
    assert len(broker.sent) == 4


def test_contract_mismatch_and_consumed_minute(desk):
    broker, invoke, submit = desk
    broker.reqContractDetails = lambda contract: [NS(contract=contract, minTick=1)]
    invoke(*submit, error="wrong_contract")
    invoke(*submit, error="replayed_bar")
    assert not broker.sent


def test_rejection_before_final_transmit(desk):
    broker, invoke, submit = desk
    place = broker.placeOrder

    def reject_stop(contract, order):
        place(contract, order)
        if order.orderType == "STP":
            broker.client.decoder.wrapper.error(order.orderId, 201, "rejected", "")

    broker.placeOrder = reject_stop
    invoke(*submit, error="broker_error")
    assert len(broker.sent) == 2 and all(not order.transmit for order in broker.sent)


def _fill_parent(desk, monkeypatch, short=False):
    broker, invoke, submit = desk
    if short:
        broker.expected_action = "SELL"
        path = Path(submit[1])
        batch = json.loads(path.read_text())
        primary = json.loads(batch["replies"]["primary"])
        batch["replies"]["primary"] = json.dumps(
            {k: primary[k] for k in ("version", "episode", "contract")} | {"side": "flat"}
        )
        path.write_text(json.dumps(batch))
    released_package(desk, monkeypatch)
    broker.fill_entry()
    return broker.executions[0]


@pytest.mark.parametrize("price", [6001.1, 6001.125, float("nan"), float("inf"), 0.0, -6001.25])
def test_off_tick_or_nonpositive_execution_price_blocks(desk, monkeypatch, price):
    broker, invoke, _ = desk
    row = _fill_parent(desk, monkeypatch)
    row.execution.price = price
    invoke("--force-close", error="unexpected_execution")
    with closing(sqlite3.connect(broker.db)) as db:
        assert db.execute("SELECT count(*) FROM fills").fetchone() == (0,)
    row.execution.price = 6001.25
    assert invoke()["executions"] == 1


@pytest.mark.parametrize("short", [False, True], ids=["buy", "sell"])
@pytest.mark.parametrize("target", [False, True], ids=["entry", "target"])
def test_limit_blocks_worse_price_and_accepts_improvement(desk, monkeypatch, short, target):
    broker, invoke, _ = desk
    row = _fill_parent(desk, monkeypatch, short)
    order = broker.sent[0]
    if target:
        invoke()
        row = deepcopy(row)
        order = broker.sent[2]
        row.execution.execId = row.commissionReport.execId = "target"
        row.execution.orderId = order.orderId
        row.execution.orderRef = order.orderRef
        row.execution.permId = order.permId
        row.execution.side = "BOT" if short else "SLD"
        row.execution.time = NOW.replace(second=20)
        broker.executions.append(row)
        for trade in broker.opens:
            trade.orderStatus.status = "Filled" if trade.order == order else "Cancelled"
            trade.order.parentPermId = broker.sent[0].permId
        broker.done.extend(broker.opens)
        broker.opens.clear()
        broker.position_rows.clear()

    buy = order.action == "BUY"
    row.execution.price = 7000 if buy else 5000
    invoke("--force-close", error="unexpected_execution")
    assert len(broker.sent) == 4
    with closing(sqlite3.connect(broker.db)) as db:
        assert db.execute("SELECT count(*) FROM fills").fetchone() == (int(target),)
    row.execution.price = order.lmtPrice + (-0.25 if buy else 0.25)
    assert invoke()["executions"] == 1 + int(target)


@pytest.mark.parametrize("short", [False, True], ids=["buy", "sell"])
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("price", None),
        ("orderRef", "other"),
        ("acctNumber", "DU9"),
        ("permId", 999),
        ("clientId", 72),
        ("orderId", 123),
        ("side", ""),
        ("shares", 2),
        ("cumQty", 2),
        ("time", NOW.replace(second=9)),
        ("conId", 12345),
        ("symbol", "ES"),
    ],
)
def test_same_execution_id_requires_agreement_between_views(desk, monkeypatch, short, field, value):
    broker, invoke, _ = desk
    row = _fill_parent(desk, monkeypatch, short)
    cached = deepcopy(row)
    broker.cached = [cached]
    # Both prices are individually possible, so the limit check alone cannot catch this.
    if field == "price":
        value = row.execution.price + (0.25 if short else -0.25)
    setattr(cached.contract if field in {"conId", "symbol"} else cached.execution, field, value)
    invoke("--force-close", error="incomplete_execution")
    assert len(broker.sent) == 4


@pytest.mark.parametrize("source", ["requested", "cached"])
def test_duplicate_execution_requires_consistent_terms(desk, monkeypatch, source):
    broker, invoke, _ = desk
    row = _fill_parent(desk, monkeypatch)
    broker.cached = [deepcopy(row)]
    duplicate = deepcopy(row)
    (broker.executions if source == "requested" else broker.cached).append(duplicate)
    state = invoke()
    assert (state["executions"], state["commission_cents"]) == (1, 60)
    if source == "cached":
        duplicate.commissionReport.commission = 0.61
        invoke("--force-close", error="incomplete_execution")
        duplicate.commissionReport.commission = 0.6
    duplicate.execution.price -= 0.25
    invoke("--force-close", error="incomplete_execution")
    assert len(broker.sent) == 4


def test_pending_revision_and_multiple_ids_for_one_contract_leg_block(desk, monkeypatch):
    broker, invoke, _ = desk
    row = _fill_parent(desk, monkeypatch)
    row.execution.pendingPriceRevision = True
    invoke("--force-close", error="unexpected_execution")
    row.execution.pendingPriceRevision = False
    corrected = deepcopy(row)
    corrected.execution.execId = corrected.commissionReport.execId = "entry.02"
    broker.executions.append(corrected)
    invoke("--force-close", error="unexpected_execution")
    assert len(broker.sent) == 4


@pytest.fixture(params=["long", "short"])
def exposed(desk, request, monkeypatch):
    broker, invoke, _ = desk
    _fill_parent(desk, monkeypatch, short=request.param == "short")
    return broker, invoke


@pytest.mark.parametrize(
    ("role", "field", "value"),
    [
        ("S", "status", "PreSubmitted"),
        ("L", "status", "PreSubmitted"),
        ("S", "whyHeld", "parent"),
        ("L", "whyHeld", "locate"),
        ("S", "remaining", 0),
        ("L", "remaining", 2),
        ("T", "remaining", 0),
        ("L", "filled", 1),
        ("S", "permId", 0),
        ("T", "whyHeld", ""),
        ("T", "whyHeld", "parent"),
        ("T", "status", "Submitted"),
    ],
)
def test_close_requires_role_specific_status(exposed, role, field, value):
    broker, invoke = exposed
    trade = next(t for t in broker.opens if t.order.orderRef.endswith("/" + role))
    setattr(trade.orderStatus, field, value)
    invoke("--force-close", error="order_mismatch")
    assert len(broker.sent) == 4


@pytest.mark.parametrize("role", ["S", "L", "T"])
def test_price_capped_exit_blocks_close_until_neutral_status(exposed, role):
    broker, invoke = exposed
    status = next(t.orderStatus for t in broker.opens if t.order.orderRef.endswith("/" + role))
    status.mktCapPrice = 6000.25
    invoke("--force-close", error="order_mismatch")
    assert len(broker.sent) == 4
    status.mktCapPrice = 0.0
    assert invoke("--force-close")["observed_legs"] == 5


@pytest.mark.parametrize("cap", ["missing", False, None, "0", float("nan"), float("inf"), -0.25])
def test_invalid_or_missing_exit_cap_blocks_close(exposed, cap):
    broker, invoke = exposed
    stop = broker.opens[0].orderStatus
    if cap == "missing":
        del stop.mktCapPrice
    else:
        stop.mktCapPrice = cap
    invoke("--force-close", error="order_mismatch")
    assert len(broker.sent) == 4


@pytest.mark.parametrize("seconds", [-1, 0, 1])
def test_timer_release_boundary(exposed, monkeypatch, seconds):
    broker, invoke = exposed
    release = NOW.replace(hour=19, minute=55, second=0)
    monkeypatch.setattr(ibkr_paper, "_now", lambda: release + timedelta(seconds=seconds))
    if seconds >= 0:
        invoke("--force-close", error="order_mismatch")
        timer = broker.opens[-1].orderStatus
        timer.status, timer.whyHeld = "Submitted", ""
    invoke("--force-close")
    assert len(broker.sent) == 5 and broker.sent[-1].action == broker.sent[1].action


@pytest.mark.parametrize(
    ("role", "field", "value"),
    [
        ("S", "auxPrice", 1),
        ("L", "ocaType", 2),
        ("T", "goodAfterTime", ""),
        ("L", "conditions", ["price"]),
        ("S", "adjustedOrderType", "TRAIL"),
        ("S", "adjustedStopPrice", 5999),
        ("L", "discretionaryAmt", 0.5),
        ("T", "activeStartTime", "16:00"),
        ("L", "conditionsCancelOrder", True),
        ("S", "modelCode", "synthetic-model"),
    ],
)
def test_identified_term_conflict_survives_ordinary_echo_and_restart(exposed, role, field, value):
    broker, invoke = exposed
    order = next(t.order for t in broker.opens if t.order.orderRef.endswith("/" + role))
    original = getattr(order, field)
    setattr(order, field, value)
    invoke("--force-close", error="order_mismatch")
    setattr(order, field, original)
    invoke("--force-close", error="unreconciled")
    with closing(sqlite3.connect(broker.db)) as db:
        assert (
            field
            in db.execute("SELECT reason FROM disputed WHERE ref=?", (order.orderRef,)).fetchone()[
                0
            ]
        )
    assert len(broker.sent) == 4


def test_reconnect_contradiction_before_ordinary_snapshot(exposed):
    broker, invoke = exposed
    connect = broker.connect

    def reconnect(*args, **kwargs):
        connect(*args, **kwargs)
        stop = broker.opens[0]
        altered = copy(stop.order)
        altered.auxPrice += 0.25
        broker.client.decoder.wrapper.openOrder(
            altered.orderId, stop.contract, altered, stop.orderStatus
        )

    broker.connect = reconnect
    invoke("--force-close", error="order_mismatch")
    broker.connect = connect
    invoke("--force-close", error="unreconciled")
    assert len(broker.sent) == 4


def test_identified_completed_order_dispute_survives_restart(exposed):
    broker, invoke = exposed
    parent = broker.done[0].order
    original = parent.lmtPrice
    parent.lmtPrice += 0.25
    invoke("--force-close", error="order_mismatch")
    parent.lmtPrice = original
    invoke("--force-close", error="unreconciled")
    assert len(broker.sent) == 4


def test_unheld_timer_before_release_blocks_close(exposed):
    broker, invoke = exposed
    timer = broker.opens[-1].orderStatus
    timer.status, timer.whyHeld = "Submitted", ""
    invoke("--force-close", error="order_mismatch")
    assert len(broker.sent) == 4


def test_first_broker_echo_dispute_precedes_acknowledgement(desk):
    broker, invoke, submit = desk
    broker.fault = "oca"
    invoke(*submit, error="order_mismatch")
    with closing(sqlite3.connect(broker.db)) as db:
        assert db.execute("SELECT ref FROM acknowledged").fetchall() == [(broker.sent[0].orderRef,)]
        assert db.execute("SELECT ref FROM disputed").fetchall() == [(broker.sent[1].orderRef,)]
    broker.fault = None
    invoke(error="unreconciled")
    assert len(broker.sent) == 2 and all(not order.transmit for order in broker.sent)


@pytest.mark.parametrize("at_connect", [False, True], ids=["requested", "reconnect"])
@pytest.mark.parametrize("multiplier", ["50", "5"], ids=["disputed", "matching"])
def test_raw_exec_details_before_wrapper_substitution(desk, monkeypatch, at_connect, multiplier):
    lib = pytest.importorskip("ib_async")
    broker, invoke, _ = desk
    session_type = lib.IB
    source = session_type()  # Real wrapper, disconnected throughout.
    monkeypatch.setattr(lib, "IB", lambda: broker)
    monkeypatch.setattr(ibkr_paper, "_library", lambda: lib)
    row = _fill_parent(desk, monkeypatch)
    ex = lib.Execution(**vars(row.execution))
    trade = lib.Trade(row.contract, broker.sent[0])
    wrapper = source.wrapper
    wrapper.permId2Trade[ex.permId] = trade
    broker.wrapper.execDetails = wrapper.execDetails
    raw = copy(row.contract)
    raw.multiplier = multiplier

    def receive(req_id, contract):
        broker.client.decoder.wrapper.execDetails(req_id, contract, ex)
        assert wrapper.fills[ex.execId].contract is trade.contract
        wrapper.commissionReport(lib.CommissionReport(**vars(row.commissionReport)))

    connect = broker.connect

    def reconnect(*args, **kwargs):
        connect(*args, **kwargs)
        if at_connect:
            receive(-1, raw)

    broker.connect = reconnect

    async def request():
        # The real wrapper creates a Future on the gateway event loop.
        rows = []
        wrapper.startReq(75, container=rows)
        receive(75, row.contract if at_connect else raw)
        wrapper.execDetailsEnd(75)
        assert rows[0].contract is trade.contract
        return rows

    broker.reqExecutions = lambda: asyncio.run(request())
    broker.fills = source.fills
    if multiplier == "5":
        assert invoke("--force-close")["observed_legs"] == 5
    else:
        invoke("--force-close", error="execution_mismatch")
        with closing(sqlite3.connect(broker.db)) as db:
            ref, reason = db.execute("SELECT ref,reason FROM disputed").fetchone()
            assert ref == ex.orderRef and ex.execId in reason and "multiplier='50'" in reason
            assert db.execute("SELECT count(*) FROM legs WHERE role='F'").fetchone() == (0,)
        # A new client cache and ordinary callbacks cannot erase the journaled dispute.
        source = session_type()
        wrapper = source.wrapper
        wrapper.permId2Trade[ex.permId] = lib.Trade(row.contract, broker.sent[0])
        broker.wrapper.execDetails = wrapper.execDetails
        broker.fills = source.fills
        raw.multiplier = "5"
        broker.connect = connect
        invoke("--force-close", error="unreconciled")
        assert len(broker.sent) == 4


@pytest.mark.parametrize("fault", ["missing_callback", "missing_multiplier", "foreign_identity"])
def test_unknown_decoded_evidence_blocks_close_without_attributing_dispute(
    desk, monkeypatch, fault
):
    broker, invoke, _ = desk
    row = _fill_parent(desk, monkeypatch)
    forwarded = []
    broker.wrapper.execDetails = lambda *args: forwarded.append(args)
    raw = copy(row.contract)
    execution = copy(row.execution)
    if fault == "missing_multiplier":
        raw.multiplier = ""
    if fault == "foreign_identity":
        execution.acctNumber = "DU9"
        raw.multiplier = "50"

    def request():
        if fault != "missing_callback":
            broker.client.decoder.wrapper.execDetails(75, raw, execution)
        return [row]

    with monkeypatch.context() as patch:
        patch.setattr(broker, "reqExecutions", request)
        invoke("--force-close", error="incomplete_execution")
    assert forwarded == ([] if fault == "missing_callback" else [(75, raw, execution)])
    with closing(sqlite3.connect(broker.db)) as db:
        assert db.execute("SELECT * FROM disputed").fetchall() == []
        assert db.execute("SELECT count(*) FROM legs WHERE role='F'").fetchone() == (0,)
    assert len(broker.sent) == 4
    assert invoke("--force-close")["observed_legs"] == 5


def test_unverified_reconnect_cannot_persist_decoded_dispute(desk, monkeypatch):
    broker, invoke, _ = desk
    row = _fill_parent(desk, monkeypatch)
    connect = broker.connect

    def reconnect(*args, **kwargs):
        connect(*args, **kwargs)
        raw = copy(row.contract)
        raw.multiplier = "50"
        broker.client.decoder.wrapper.execDetails(-1, raw, row.execution)
        broker.accounts = ["DU9"]

    with monkeypatch.context() as patch:
        patch.setattr(broker, "connect", reconnect)
        invoke("--force-close", error="paper_identity")
    with closing(sqlite3.connect(broker.db)) as db:
        assert db.execute("SELECT * FROM disputed").fetchall() == []
    assert len(broker.sent) == 4
    broker.accounts = [ACCOUNT]
    assert invoke("--force-close")["observed_legs"] == 5
