"""Funnel metrics and watchdog flags over invented loop state (no licensed data)."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from algua.futures import funnel

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)


def _cycle(minutes_ago, rc=0, kind="paper", from_source=()):
    stamp = (NOW - timedelta(minutes=minutes_ago)).strftime("%Y%m%dT%H%M%SZ")
    return {"stamp": stamp, "cycle": 1, "agent_rc": rc, "model": "xai/grok", "total_trials": 99,
            "source": {"id": "s", "kind": kind}, "from_source": list(from_source),
            "accepted": ["a", "b"], "rejected": [], "scored": ["a"]}


@pytest.fixture
def base(tmp_path, monkeypatch):
    monkeypatch.setenv("ALGUA_FUTURES_IDEA_DIR", str(tmp_path))
    (tmp_path / "loop").mkdir()
    (tmp_path / "sources" / "queue").mkdir(parents=True)
    (tmp_path / "sources" / "queue" / "x.json").write_text("{}")
    return tmp_path


def _write(base, cycles):
    lines = "\n".join(json.dumps(c) for c in cycles)
    (base / "loop" / "cycles.jsonl").write_text(lines + "\n")


def test_status_counts_last_24h_and_source_yield(base):
    _write(base, [_cycle(60 * 30), _cycle(50, kind="x", from_source=["a"]), _cycle(20)])
    st = funnel.status(base, NOW)
    assert st["last_24h"]["cycles"] == 2 and st["last_24h"]["accepted"] == 4
    assert st["last_cycle"]["age_min"] == 20
    assert st["sources"]["yield_by_kind"] == {"paper": {"pulls": 2, "ideas": 0},
                                              "x": {"pulls": 1, "ideas": 1}}
    assert st["sources"]["queued"] == 1


def test_watchdog_is_green_when_fresh_and_writes_health(base):
    _write(base, [_cycle(20)])
    health = funnel.watchdog(base, NOW)
    assert health["healthy"] or health["flags"] == ["disk_low"]
    assert json.loads((base / "loop" / "health.json").read_text())["flags"] == health["flags"]


def test_watchdog_flags_stall_failures_and_empty_queue(base):
    _write(base, [_cycle(400, rc=1), _cycle(300, rc=1), _cycle(200, rc=1)])
    (base / "sources" / "queue" / "x.json").unlink()
    flags = funnel.watchdog(base, NOW)["flags"]
    assert {"worker_stalled", "worker_failing", "sources_empty"} <= set(flags)


def test_stall_during_quota_backoff_is_named_as_such(base):
    _write(base, [_cycle(400)])
    (base / "loop" / "backoff").mkdir()
    (base / "loop" / "backoff" / "xai_grok").write_text(str(int(NOW.timestamp()) + 600))
    assert "worker_quota_backoff" in funnel.watchdog(base, NOW)["flags"]
