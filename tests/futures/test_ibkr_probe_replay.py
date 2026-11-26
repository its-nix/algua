"""Adversarial edits to the desk's synthetic callback ledger."""

from datetime import UTC, datetime

import pytest

from scripts.ibkr_probe.replay import replay


def test_empty_history_cannot_qualify():
    result = replay(
        dict(
            case="P08",
            variant="missing-history",
            side="long",
            intended={},
            gat="2026-12-01T20:55:00Z",
            deadline="2026-12-01T21:00:00Z",
            events=[],
        )
    )
    assert result["verdict"] == "inconclusive"
    assert result["slot_occupied"]


def test_naive_clock_is_refused():
    with pytest.raises(ValueError, match="zone"):
        replay(
            dict(
                case="P10",
                variant="winter",
                side="long",
                events=[],
                intended={},
                gat="2026-12-01T20:55:00",
                deadline=datetime(2026, 12, 1, 21, tzinfo=UTC).isoformat(),
            )
        )


def episode(case, variant):
    from scripts.ibkr_probe.scenarios import scenarios

    return next(t for t in scenarios() if (t["case"], t["variant"]) == (case, variant))


def event(trace, kind, role=None):
    return next(
        e for e in trace["events"] if e["kind"] == kind and (role is None or e.get("role") == role)
    )


def test_reversal_after_flat_and_duplicate_identity():
    t = episode("P08", "reset-round-trip")
    assert replay(t)["position_path"] == [0, 1, 0]
    duplicate = [
        e for e in t["events"] if e.get("exec_id") == "exec-S" and e["kind"] == "execution"
    ][-1]
    duplicate["exec_id"] = "second-distinct-fill"
    r = replay(t)
    assert r["verdict"] == "fail" and r["position_path"] == [0, 1, 0, -1]


def test_conflicting_execution_correction_retains_slot():
    t = episode("P08", "reset-round-trip")
    dup = [e for e in t["events"] if e.get("exec_id") == "exec-S" and e["kind"] == "execution"][-1]
    dup["signed_qty"] = -2
    r = replay(t)
    assert r["verdict"] == "inconclusive" and r["slot_occupied"]


@pytest.mark.parametrize("mutation", ["echo", "both", "missing-peer", "not-working", "cancel"])
def test_group_and_continuous_coverage(mutation):
    t = episode("P05", "owner-close")
    at = event(t, "send", "F")
    if mutation in {"echo", "both"}:
        event(t, "echo", "F")["fields"]["ocaGroup"] = "independent-close"
        if mutation == "both":
            t["intended"]["F"]["ocaGroup"] = "independent-close"
    elif mutation == "missing-peer":
        t["events"] = [
            e for e in t["events"] if not (e.get("role") == "T" and e.get("status") == "cancelled")
        ]
    elif mutation == "not-working":
        t["events"].insert(t["events"].index(at), dict(at, kind="status", role="S", status="held"))
    else:
        t["events"].insert(t["events"].index(at), dict(at, kind="cancel_request", role="S"))
    r = replay(t)
    if mutation == "missing-peer":
        assert r["verdict"] == "inconclusive" and r["slot_occupied"]
    else:
        assert r["verdict"] == "fail"


def test_flat_snapshot_cannot_substitute_for_an_unknown_send():
    t = episode("P08", "missing-history")
    t["events"][-1].update(complete=True, position=1)
    r = replay(t)
    assert r["verdict"] == "inconclusive" and r["slot_occupied"] and r["blocked"]


def test_missing_outage_evidence_and_execution_after_reconnect():
    t = episode("P04", "gateway-down")
    t["events"] = [e for e in t["events"] if e["kind"] != "down"]
    assert replay(t)["verdict"] == "inconclusive"
    t = episode("P04", "gateway-down")
    fill = event(t, "execution", "T")
    fill["time"] = fill["arrival"]
    assert replay(t)["verdict"] == "fail"


def test_alert_missing_on_lost_cover_is_separate_response_failure():
    t = episode("P13", "stop-held")
    assert replay(t)["response"] == "pass"
    t["events"] = [e for e in t["events"] if e["kind"] != "alert"]
    assert replay(t)["response"] == "fail"


def test_activating_child_before_entry_is_a_failure():
    t = episode("P02", "unfilled-price-cross")
    active = next(e for e in t["events"] if e.get("role") == "S" and e.get("status") == "working")
    active["time"] = event(t, "price_cross", "S")["time"]
    assert replay(t)["verdict"] == "fail"


def test_capture_cannot_be_relabelled_by_replay():
    t = episode("P04", "gateway-down")
    t["source"] = "paper_session_callbacks"
    with pytest.raises(ValueError, match="synthetic"):
        replay(t)
