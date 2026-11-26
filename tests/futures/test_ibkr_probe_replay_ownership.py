"""Ownership evidence must survive omissions, identity conflicts and callback delays."""

from datetime import datetime, timedelta

import pytest

from scripts.ibkr_probe.replay import replay
from scripts.ibkr_probe.scenarios import scenarios


def episode(case, variant):
    return next(t for t in scenarios() if (t["case"], t["variant"]) == (case, variant))


def test_unknown_working_order_on_another_contract_survives_flat_snapshot():
    trace = episode("P04", "gateway-down")
    final = trace["events"][-1]
    trace["events"].insert(
        -1,
        dict(
            kind="unknown_order",
            account=final["account"],
            con_id=918273,
            status="working",
            time=final["time"],
            arrival=final["arrival"],
        ),
    )
    result = replay(trace)
    assert result["slot_occupied"]
    assert result["verdict"] != "pass"


def test_snapshot_must_cover_last_sibling_cancellation():
    trace = episode("P04", "gateway-down")
    cancellations = [e for e in trace["events"] if e.get("status") == "cancelled"]
    trace["events"][-1]["time"] = cancellations[-2]["time"]
    result = replay(trace)
    assert result["slot_occupied"]
    assert "final complete account reconciliation absent" in result["missing"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("account", "other-account"),
        ("acctNumber", "other-account"),
        ("contract", {}),
        ("con_id", 999),
        ("conId", 999),
        ("orderId", 999),
        ("permId", 999),
        ("orderRef", "other-episode:T"),
    ],
)
def test_foreign_timer_fill_cannot_flatten_episode(field, value):
    trace = episode("P10", "winter")
    fill = next(e for e in trace["events"] if e.get("exec_id") == "exec-T")
    fill[field] = value
    result = replay(trace)
    assert result["position_path"] == [0, 1]
    assert result["flat_time"] is None
    assert result["slot_occupied"]


@pytest.mark.parametrize("seconds,occupied", [(-1, False), (0, True), (1, True)])
def test_delayed_working_callback_uses_effective_time(seconds, occupied):
    trace = episode("P10", "winter")
    cancel = next(
        e for e in trace["events"] if (e.get("role"), e.get("status")) == ("S", "cancelled")
    )
    final = trace["events"][-1]
    effective = datetime.fromisoformat(cancel["time"]) + timedelta(seconds=seconds)
    trace["events"].insert(
        -1, dict(cancel, arrival=final["arrival"], time=effective.isoformat(), status="working")
    )
    result = replay(trace)
    assert result["slot_occupied"] is occupied
    assert (result["verdict"] == "pass") is (not occupied)


def test_duplicate_execution_cannot_hide_conflicting_contract_alias():
    trace = episode("P10", "winter")
    fill = next(e for e in trace["events"] if e.get("exec_id") == "exec-T")
    trace["events"].insert(trace["events"].index(fill) + 1, dict(fill, conId=999))
    result = replay(trace)
    assert result["position_path"] == [0, 1, 0]
    assert result["slot_occupied"]


def test_final_snapshot_reporting_exposure_retains_slot():
    trace = episode("P04", "gateway-down")
    trace["events"][-1]["position"] = 1
    result = replay(trace)
    assert result["verdict"] == "fail"
    assert result["slot_occupied"]
