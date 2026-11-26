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
