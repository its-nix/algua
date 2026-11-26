"""Mutations of the baseline synthetic evidence, independent of generator changes."""

import pytest

from scripts.ibkr_probe.replay import replay
from scripts.ibkr_probe.scenarios import scenarios


def episode(case, variant):
    return next(t for t in scenarios() if (t["case"], t["variant"]) == (case, variant))


def assert_unresolved(trace):
    result = replay(trace)
    assert result["verdict"] == "inconclusive", result
    assert result["slot_occupied"]


@pytest.mark.parametrize("stale", ["absent", "delayed"])
def test_pre_outage_snapshot_cannot_release_slot(stale):
    trace = episode("P01", "gateway-before-P")
    final = trace["events"].pop()
    if stale == "delayed":
        trace["events"].append(dict(final, time=trace["events"][0]["time"]))
    assert_unresolved(trace)


def test_ambiguous_send_after_reconciliation_invalidates_flatness():
    trace = episode("P01", "gateway-after-T")
    final = trace["events"][-1]
    trace["events"].extend(
        [
            dict(final, kind="unknown_send", role="T"),
            dict(final, kind="status", role="T", status="cancelled"),
        ]
    )
    trace["events"].append(dict(final))
    assert_unresolved(trace)


@pytest.mark.parametrize("identity", ["account", "contract", "conId"])
def test_foreign_snapshot_cannot_reconcile_episode(identity):
    trace = episode("P10", "winter")
    foreign = {"account": "foreign", "contract": {**trace["contract"], "conId": 999}, "conId": 999}
    trace["events"][-1][identity] = foreign[identity]
    assert_unresolved(trace)


@pytest.mark.parametrize("identity", ["perm_id", "permId", "order_id", "orderRef"])
def test_conflicting_execution_identity_retains_slot(identity):
    trace = episode("P10", "winter")
    fill = next(e for e in trace["events"] if e["kind"] == "execution")
    fill[identity] = "foreign" if identity == "orderRef" else 999
    assert_unresolved(trace)


@pytest.mark.parametrize("variant", ["S-at-gat", "L-at-gat"])
def test_at_gat_price_winner_needs_timer_eligibility(variant):
    trace = episode("P03", variant)
    trace["events"] = [
        e for e in trace["events"] if (e.get("role"), e.get("status")) != ("T", "working")
    ]
    assert_unresolved(trace)


def test_full_execution_requires_consistent_terminal_outcome():
    trace = episode("P03", "S-before-gat")
    terminal = next(
        e for e in trace["events"] if (e.get("role"), e.get("status")) == ("S", "filled")
    )
    terminal["status"] = "cancelled"
    assert_unresolved(trace)


def test_explicit_matching_identities_reconcile():
    trace = episode("P10", "winter")
    echoes = {e["role"]: e for e in trace["events"] if e["kind"] == "echo"}
    for e in trace["events"]:
        if e["kind"] == "snapshot":
            e.update(account=trace["intended"]["P"]["account"], contract=trace["contract"])
        elif e["kind"] == "execution":
            echo = echoes[e["role"]]
            e.update(perm_id=echo["perm_id"], order_id=echo["fields"]["orderId"])
    result = replay(trace)
    assert result["verdict"] == "pass", result
    assert not result["slot_occupied"]


@pytest.mark.parametrize(
    ("kind", "field"),
    [
        ("snapshot", "account"),
        ("snapshot", "contract"),
        ("execution", "perm_id"),
        ("execution", "order_id"),
        ("execution", "order_ref"),
    ],
)
def test_missing_identity_retains_slot(kind, field):
    trace = episode("P10", "winter")
    event = next(e for e in reversed(trace["events"]) if e["kind"] == kind)
    del event[field]
    assert_unresolved(trace)
