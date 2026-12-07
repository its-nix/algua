"""Exercise coverage and trace mutations through the offline command's normal entry point."""

import json
import sys

import pytest

from scripts.ibkr_probe import __main__ as probe
from scripts.ibkr_probe.scenarios import scenarios


def run(monkeypatch, capsys, traces, *flags):
    monkeypatch.setattr(probe, "scenarios", lambda: iter(traces))
    monkeypatch.setattr(sys, "argv", ["ibkr_probe", *flags])
    code = probe.main()
    return code, json.loads(capsys.readouterr().out)


def test_all_catalog_variants(monkeypatch, capsys):
    code, output = run(monkeypatch, capsys, scenarios())
    assert code == 0, [r for r in output["results"] if not r["matched_expectation"]]
    assert len(output["results"]) == 124
    assert output["simulated_verdicts"] == {"pass": 84, "fail": 36, "inconclusive": 4}


@pytest.mark.parametrize(
    "flags,sides",
    [
        ([], ["long", "short"]),
        (["--case", "P04", "--variant", "gateway-down"], ["long", "short"]),
        (["--side", "short"], ["short"]),
    ],
)
def test_missing_gateway_down_pair(monkeypatch, capsys, flags, sides):
    traces = (t for t in scenarios() if t["variant"] != "gateway-down")
    code, output = run(monkeypatch, capsys, traces, *flags)
    assert code == 1
    assert output["coverage_errors"]["missing"] == [["P04", "gateway-down", s] for s in sides]


def test_duplicate_cannot_replace_missing_side(monkeypatch, capsys):
    t = next(t for t in scenarios() if t["variant"] == "gateway-down")
    extra = dict(t, variant="other")
    code, output = run(monkeypatch, capsys, [t, extra, t], "--case", "P04")
    assert code == 1
    assert output["coverage_errors"]["duplicates"] == [["P04", "gateway-down", "long"]]
    assert output["coverage_errors"]["unexpected"] == [["P04", "other", "long"]]
    assert ["P04", "gateway-down", "short"] in output["coverage_errors"]["missing"]


@pytest.mark.parametrize(
    "variant,mutation",
    [
        ("unsupported-gat", "code"),
        ("reject-S-exposed", "leg"),
        ("reject-S-exposed", "timing"),
        ("S-before-ack-rejected", "response"),
        ("halt-through-deadline", "timing"),
        ("missing-history", "missing-incident"),
    ],
)
def test_negative_verdict_alone_cannot_match(monkeypatch, capsys, variant, mutation):
    t = next(t for t in scenarios() if t["variant"] == variant)
    events = t["events"]
    if mutation == "code":
        next(e for e in events if e["kind"] == "fault")["code"] = 0
    elif mutation == "leg":
        for e in events:
            if e["kind"] == "fault" or e.get("status") == "rejected":
                e["role"] = "L"
    elif mutation == "response":
        events[:] = [
            e
            for e in events
            if not (e["kind"] == "alert" and e["reason"] == "group no longer working")
        ]
    elif mutation == "missing-incident":
        events[:] = [e for e in events if e["kind"] != "history_gap"]
    else:
        kind = "fault" if variant.startswith("reject") else "resume"
        event = next(e for e in events if e["kind"] == kind)
        event["time"] = events[0]["time"]
    code, output = run(monkeypatch, capsys, [t], "--variant", variant, "--side", t["side"])
    assert code == 1
    (result,) = output["results"]
    assert result["verdict"] == t["expected_verdict"]
    assert result["expectation_errors"]
    assert not result["matched_expectation"]


@pytest.mark.parametrize(
    "variant,kind,anchor",
    [
        ("reject-S-before-fill", "fault", "send"),
        ("reject-S-exposed", "alert", "fault"),
        ("unsupported-gat", "block", "fault"),
        ("S-before-ack-rejected", "alert", "fault"),
        ("system-cancel", "fault", "status"),
    ],
)
def test_incident_cannot_predate_its_cause(monkeypatch, capsys, variant, kind, anchor):
    t = next(t for t in scenarios() if t["variant"] == variant)
    events = t["events"]
    cause = next(
        i
        for i, e in enumerate(events)
        if e["kind"] == anchor
        and (anchor != "send" or e["role"] == "S")
        and (anchor != "status" or e["status"] == "cancelled")
    )
    next(e for e in events if e["kind"] == kind)["time"] = events[cause - 1]["time"]
    code, output = run(monkeypatch, capsys, [t], "--variant", variant, "--side", t["side"])
    (result,) = output["results"]
    assert result["verdict"] == t["expected_verdict"]
    assert code == 1 and result["expectation_errors"]


def test_delayed_rejected_status_can_be_effective_at_fault(monkeypatch, capsys):
    t = next(t for t in scenarios() if t["variant"] == "reject-S-exposed")
    fault = next(e for e in t["events"] if e["kind"] == "fault")
    status = next(e for e in t["events"] if e.get("status") == "rejected")
    status["time"] = fault["time"]
    assert status["arrival"] > fault["arrival"]
    code, output = run(monkeypatch, capsys, [t], "--variant", t["variant"], "--side", t["side"])
    assert code == 0, output


def test_fault_callback_before_named_send_cannot_match(monkeypatch, capsys):
    t = next(t for t in scenarios() if t["variant"] == "reject-S-before-fill")
    events = t["events"]
    send = next(i for i, e in enumerate(events) if (e["kind"], e.get("role")) == ("send", "S"))
    fault = next(e for e in events if e["kind"] == "fault")
    # Equal effective instants isolate the callback-order requirement.
    fault.update(time=events[send]["time"], arrival=events[send]["arrival"])
    events.remove(fault)
    events.insert(send, fault)
    code, output = run(monkeypatch, capsys, [t], "--variant", t["variant"], "--side", t["side"])
    (result,) = output["results"]
    assert code == 1
    assert any("missing ordered fault" in error for error in result["expectation_errors"])
