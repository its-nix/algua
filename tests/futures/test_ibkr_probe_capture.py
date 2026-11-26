import json
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest

from scripts.ibkr_probe.capture import capture_paper_session
from scripts.ibkr_probe.intake import read_capture
from scripts.ibkr_probe.orders import build_orders


class Event(list):
    def connect(self, callback):
        self.append(callback)

    def disconnect(self, callback):
        self.remove(callback)

    def emit(self, *args):
        for callback in list(self):
            callback(*args)


class Session:
    def __init__(self, accounts, ready=True):
        self.accounts = accounts
        self.ready = ready
        self.client = SimpleNamespace(
            serverVersion=lambda: 180,
            decoder=SimpleNamespace(
                wrapper=SimpleNamespace(error=lambda reqId, errorCode, errorString, extra: None)
            ),
        )
        self.disconnectedEvent = Event()

    def isConnected(self):
        return self.ready

    def managedAccounts(self):
        return self.accounts


def capture(session, path, account="DU123456"):
    package = build_orders(
        "example",
        "long",
        date(2026, 11, 23),
        datetime(2026, 11, 23, 21, tzinfo=UTC),
        account=account or "unknown",
        con_id=1,
        expiry=date(2026, 12, 18),
    )
    return capture_paper_session(
        session,
        account,
        path,
        case="P04",
        variant="gateway-down",
        side="long",
        gateway_version="fixture",
        presets="fixture",
        package=package,
    )


@pytest.fixture(autouse=True)
def library_version(monkeypatch):
    monkeypatch.setattr("scripts.ibkr_probe.capture.version", lambda _: "2.1.0")


@pytest.mark.parametrize(
    ("accounts", "ready", "expected"),
    [
        ([], True, "DU123456"),
        (["DU123456"], False, "DU123456"),
        (["U123456"], True, "U123456"),
        (["DU123456", "U654321"], True, "DU123456"),
        (["DU123456"], True, "DU654321"),
        ([""], True, ""),
    ],
)
def test_refuse_before_subscribing_or_creating_file(tmp_path, accounts, ready, expected):
    path = tmp_path / "capture.jsonl"
    with pytest.raises(ValueError, match="paper"):
        with capture(Session(accounts, ready), path, expected):
            pytest.fail("unexpected capture")
    assert not path.exists()


def test_disconnect_closes_identity_and_does_not_certify_outage(tmp_path):
    path = tmp_path / "capture.jsonl"
    session = Session(["DU123456"])
    with capture(session, path):
        session.client.decoder.wrapper.error(7, 338, "GAT disabled for DU123456", None)
        session.disconnectedEvent.emit()
        session.client.decoder.wrapper.error(8, 1, "later session", None)
    records = [json.loads(line) for line in path.read_text().splitlines()]
    assert [r["kind"] for r in records] == ["start", "error", "disconnectedEvent", "end"]
    assert records[1]["payload"]["errorCode"] == 338
    assert "DU123456" not in path.read_text()
    assert records[-1]["construction_verdict"] == "unassessed"
    assert path.stat().st_mode & 0o777 == 0o600
    assert not session.disconnectedEvent
    with pytest.raises(FileExistsError), capture(session, path):
        pass


@pytest.mark.parametrize("final_callback", [True, False])
def test_identity_change_terminates_capture(tmp_path, final_callback):
    path = tmp_path / "capture.jsonl"
    session = Session(["DU123456"])
    with capture(session, path):
        session.accounts = ["U123456"]
        if final_callback:
            session.client.decoder.wrapper.error(2, 999, "from another session", None)
    records = [json.loads(line) for line in path.read_text().splitlines()]
    assert [r["kind"] for r in records] == ["start", "identity_lost", "end"]
    assert records[-1]["callback_capture_failed"] is True
    assert "another session" not in path.read_text()


def test_records_inbound_echo_before_library_merges_trade(tmp_path):
    @dataclass
    class Order:
        account: str = "DU123456"
        parentId: int = 0

    path = tmp_path / "echo.jsonl"
    session = Session(["DU123456"])
    original = session.client.decoder.wrapper

    def openOrder(orderId, contract, order, orderState):
        order.parentId = 1

    original.openOrder = openOrder
    order = Order()
    with capture(session, path):
        session.client.decoder.wrapper.openOrder(2, {"conId": 1}, order, {})
    records = [json.loads(line) for line in path.read_text().splitlines()]
    assert records[1]["payload"]["order"] == {"account": "[paper-account]", "parentId": 0}
    assert order.parentId == 1
    assert session.client.decoder.wrapper is original


@dataclass
class Order:
    account: str | None


@dataclass
class Execution:
    acctNumber: str | None


@pytest.mark.parametrize("identity", ["DU123456", "", " ", None, "OTHER", "missing"])
@pytest.mark.parametrize("name", ["openOrder", "completedOrder", "execDetails", "position"])
def test_required_identity_and_passive_forwarding(tmp_path, name, identity):
    # Empty decoded objects model a missing nested field. Omit the direct account
    # argument altogether to exercise a wrapper with a defaulted position account.
    order = {} if identity == "missing" else Order(identity)
    execution = {} if identity == "missing" else Execution(identity)
    seen = []
    cases = {
        "openOrder": (
            lambda orderId, contract, order, orderState: seen.append(order),
            {"orderId": 7, "contract": {}, "order": order, "orderState": {}},
            order,
        ),
        "completedOrder": (
            lambda contract, order, orderState: seen.append(order),
            {"contract": {}, "order": order, "orderState": {}},
            order,
        ),
        "execDetails": (
            lambda reqId, contract, execution: seen.append(execution),
            {"reqId": 7, "contract": {}, "execution": execution},
            execution,
        ),
        "position": (
            lambda account=None: seen.append(account),
            {} if identity == "missing" else {"account": identity},
            None if identity == "missing" else identity,
        ),
    }
    callback, kwargs, forwarded = cases[name]
    session = Session(["DU123456"])
    original = session.client.decoder.wrapper
    setattr(original, name, callback)
    original.error = lambda reqId, errorCode, errorString, extra: seen.append(errorString)
    path = tmp_path / "capture.jsonl"
    with capture(session, path):
        wrapper = session.client.decoder.wrapper
        getattr(wrapper, name)(**kwargs)
        wrapper.error(7, 1, "later", None)
        session.disconnectedEvent.emit()
    assert seen == [forwarded, "later"]
    assert session.client.decoder.wrapper is original
    records = [json.loads(line) for line in path.read_text().splitlines()]
    valid = identity == "DU123456"
    expected = [name, "error", "disconnectedEvent"] if valid else ["identity_lost"]
    assert [r["kind"] for r in records] == ["start", *expected, "end"]
    assert records[-1]["callback_capture_failed"] is (not valid)
    assert "OTHER" not in path.read_text()


@pytest.mark.parametrize(
    ("name", "args", "payload"),
    [
        ("orderStatus", (7, "Filled"), {"orderId": 7, "status": "Filled"}),
        ("orderBound", (31, 2, 7), {"reqId": 31, "apiClientId": 2, "apiOrderId": 7}),
        ("commissionReport", ({"execId": "e7"},), {"commissionReport": {"execId": "e7"}}),
        (
            "error",
            (7, 338, "disabled", None),
            {"reqId": 7, "errorCode": 338, "errorString": "disabled", "extra": None},
        ),
        ("openOrderEnd", (), {}),
        ("completedOrdersEnd", (), {}),
        ("execDetailsEnd", (5,), {"reqId": 5}),
        ("positionEnd", (), {}),
    ],
)
def test_accountless_callbacks_keep_correlation_fields(tmp_path, name, args, payload):
    session = Session(["DU123456"])
    original = session.client.decoder.wrapper
    handlers = {
        "orderStatus": lambda orderId, status: 1,
        "orderBound": lambda reqId, apiClientId, apiOrderId: 1,
        "commissionReport": lambda commissionReport: 1,
        "error": lambda reqId, errorCode, errorString, extra: 1,
        "execDetailsEnd": lambda reqId: 1,
    }
    setattr(original, name, handlers.get(name, lambda: 1))
    path = tmp_path / "capture.jsonl"
    with capture(session, path):
        assert getattr(session.client.decoder.wrapper, name)(*args) == 1
    start, event, end = map(json.loads, path.read_text().splitlines())
    assert start["kind"] == "start"
    assert (event["kind"], event["payload"]) == (name, payload)
    assert end["kind"] == "end"
    assert end["callback_capture_failed"] is False
    summary = read_capture(path)
    assert summary["callbacks_requiring_correlation"] == 1
    assert summary["account_scoped_callbacks"] == 0
    assert summary["episode_attribution"] == "unverified"


@pytest.fixture
def captured(tmp_path):
    path = tmp_path / "private-fixture-name.jsonl"
    session = Session(["DU123456"])
    wrapper = session.client.decoder.wrapper
    wrapper.position = lambda account: None
    wrapper.openOrderEnd = lambda: None
    with capture(session, path):
        inbound = session.client.decoder.wrapper
        inbound.position("DU123456")
        inbound.error(1, 338, "sensitive fixture detail", None)
        inbound.openOrderEnd()
    return path


def test_offline_summary_keeps_provenance_and_correlation_limits(captured):
    result = subprocess.run(
        [sys.executable, "-m", "scripts.ibkr_probe.intake", str(captured)],
        capture_output=True,
        text=True,
        check=True,
    )
    summary = json.loads(result.stdout)
    assert summary["capture_status"] == "complete"
    assert summary["declared_source"] == "paper_session_callbacks"
    assert summary["callback_counts"] == {"position": 1, "error": 1, "openOrderEnd": 1}
    assert summary["account_scoped_callbacks"] == 1
    assert summary["callbacks_requiring_correlation"] == 2
    assert summary["episode_attribution"] == "unverified"
    assert summary["construction_verdict"] == "unassessed"
    assert set(summary["missing_evidence"]) == {
        "pre_send_execution_journal",
        "independent_outage_interval",
        "dated_exchange_session_schedule",
        "complete_account_wide_reconciliation",
    }
    assert not result.stderr
    assert all(
        s not in result.stdout for s in ("fixture", "DU123456", "paper-account", "gateway-down")
    )


@pytest.mark.parametrize(
    ("mutation", "reason"),
    [
        ("partial", "truncated_record"),
        ("missing_end", "missing_end"),
        ("unsupported", "unsupported_decoder_version"),
        ("source", "invalid_start"),
        ("account", "invalid_callback_account"),
        ("after_end", "record_after_stop"),
        ("local_event", "unexpected_record"),
        ("forged_verdict", "invalid_end"),
        ("after_disconnect", "record_after_stop"),
        ("too_large", "record_too_large"),
    ],
)
def test_reject_invalid_capture(captured, mutation, reason):
    records = list(map(json.loads, captured.read_text().splitlines()))
    if mutation == "partial":
        captured.write_bytes(captured.read_bytes()[:-5])
    elif mutation == "too_large":
        captured.write_bytes(b"a" * (1024 * 1024 + 1))
    else:
        if mutation == "missing_end":
            records.pop()
        elif mutation == "unsupported":
            records[0]["payload"]["ib_async"] = "private-version"
        elif mutation == "source":
            records[0]["source"] = "simulated"
        elif mutation == "account":
            records[1]["payload"]["account"] = "[account]"
        elif mutation == "after_end":
            records.append(records[1])
        elif mutation == "forged_verdict":
            records[-1]["construction_verdict"] = "pass"
        elif mutation == "after_disconnect":
            records.insert(1, dict(records[1], kind="disconnectedEvent", payload=None))
        elif mutation == "local_event":
            records[1]["kind"] = "submit"
        captured.write_text("".join(json.dumps(r) + "\n" for r in records))
    summary = read_capture(captured)
    assert summary["error"] == reason
    assert summary["capture_status"] == "invalid"
    assert summary["construction_verdict"] == "unassessed"


@pytest.mark.parametrize("stop", ["disconnectedEvent", "identity_lost", "callback_capture_failed"])
def test_interrupted_files_never_report_completion(tmp_path, stop):
    path = tmp_path / "capture.jsonl"
    session = Session(["DU123456"])
    if stop == "callback_capture_failed":
        with pytest.raises(RuntimeError, match="incomplete"), capture(session, path):
            session.client.decoder.wrapper.error(1, 1, object(), None)
    else:
        with capture(session, path):
            if stop == "identity_lost":
                session.accounts = []
            else:
                session.disconnectedEvent.emit()
    summary = read_capture(path)
    assert summary["capture_status"] == stop
    assert summary["construction_verdict"] == "unassessed"
