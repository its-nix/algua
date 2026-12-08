"""Funnel metrics and the watchdog verdict (funnel spec §§5.3-5.4).

Reads only loop state the idea cycle already writes (``loop/cycles.jsonl``, ``loop/backoff/``,
``loop/candidates.json``), the source queue and the calibration table. No model runs, nothing is
scored, and the sealed years are never touched. ``status`` is the one read the supervisor and the
dashboard use. ``watchdog`` adds the red flags, writes ``loop/health.json`` and lets the caller exit
non-zero, so a red funnel shows as a failed unit in ``systemctl --failed``.
"""

import json
import shutil
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

STALL_AFTER = timedelta(minutes=120)  # a cycle is killed at 90 min (TimeoutStartSec=5400)
FAILING_RUN = 3  # this many consecutive cycles without a model's work
MIN_FREE_GB = 5.0


def _stamp(s: str) -> datetime:
    return datetime.strptime(s, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)


def read_cycles(loop: Path) -> list[dict[str, Any]]:
    path = loop / "cycles.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _backed_off(loop: Path, now: datetime) -> list[str]:
    d = loop / "backoff"
    if not d.exists():
        return []
    return sorted(f.name for f in d.iterdir() if int(f.read_text().strip() or 0) > now.timestamp())


def status(base: Path, now: datetime | None = None) -> dict[str, Any]:
    """Throughput over the last 24 hours, source yield, screen state and calibration power."""
    from algua.futures import idea_sources, screen
    from algua.futures.screen_calibration import summary

    now = now or datetime.now(UTC)
    loop = base / "loop"
    cycles = read_cycles(loop)
    day = [c for c in cycles if now - _stamp(c["stamp"]) <= timedelta(hours=24)]
    last = cycles[-1] if cycles else None
    by_kind: dict[str, dict[str, int]] = {}
    for c in cycles:
        kind = (c.get("source") or {}).get("kind")
        if kind:
            row = by_kind.setdefault(kind, {"pulls": 0, "ideas": 0})
            row["pulls"] += 1
            row["ideas"] += len(c.get("from_source") or [])
    cal = summary()["cells"]
    power = {f"f{c['f']}_q{c['q']}": c["screen_pass_rate"] for c in cal}
    cands = loop / "candidates.json"
    return {
        "now": now.isoformat(timespec="seconds"),
        "last_cycle": None if last is None else {
            "cycle": last["cycle"], "stamp": last["stamp"], "agent_rc": last["agent_rc"],
            "model": last.get("model"),
            "age_min": int((now - _stamp(last["stamp"])).total_seconds() // 60),
        },
        "last_24h": {
            "cycles": len(day),
            "agent_failures": sum(c["agent_rc"] != 0 for c in day),
            "accepted": sum(len(c.get("accepted") or []) for c in day),
            "rejected_at_import": sum(len(c.get("rejected") or []) for c in day),
            "scored": sum(len(c.get("scored") or []) for c in day),
            "models": dict(Counter(c.get("model") or "-" for c in day)),
        },
        "models_backed_off": _backed_off(loop, now),
        "screen": screen.CURRENT,
        "total_trials": last.get("total_trials") if last else None,
        "candidates": len(json.loads(cands.read_text())) if cands.exists() else 0,
        "sources": {**idea_sources.status(base / "sources"), "yield_by_kind": by_kind},
        "calibration_pass_rate": power,
    }


def _flags(st: dict[str, Any], cycles: list[dict[str, Any]], free_gb: float) -> list[str]:
    flags = []
    last = st["last_cycle"]
    if last is None or last["age_min"] > STALL_AFTER.total_seconds() / 60:
        flags.append("worker_quota_backoff" if st["models_backed_off"] else "worker_stalled")
    tail = cycles[-FAILING_RUN:]
    if len(tail) == FAILING_RUN and all(c["agent_rc"] != 0 for c in tail):
        flags.append("worker_failing")
    if st["sources"]["queued"] == 0:
        flags.append("sources_empty")
    if free_gb < MIN_FREE_GB:
        flags.append("disk_low")
    return flags


def watchdog(base: Path, now: datetime | None = None) -> dict[str, Any]:
    """Status plus red flags, written atomically to loop/health.json."""
    st = status(base, now)
    free_gb = round(shutil.disk_usage(base).free / 1e9, 1)
    flags = _flags(st, read_cycles(base / "loop"), free_gb)
    health = {"healthy": not flags, "flags": flags, "disk_free_gb": free_gb, **st}
    out = base / "loop" / "health.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(health, indent=1))
    tmp.replace(out)
    return health
