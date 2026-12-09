"""Post funnel events to the owner's ops Discord channel (funnel spec §5.4).

The watchdog calls ``notify`` after it writes ``loop/health.json``. It posts:

- a red alert when the set of red flags changes, and a recovery when it clears;
- one heartbeat line per UTC day, from ``HEARTBEAT_HOUR_UTC``;
- every message waiting in ``loop/outbox/*.txt`` (the hourly supervisor drops its report there),
  deleting each file only after Discord accepted it.

The webhook URL arrives only as the systemd credential ``discord_webhook``
(``LoadCredential=`` in ``algua-futures-watchdog.service``), so it never sits in an environment
file a model-driven unit loads. Without the credential, notification is off. A failed post never
changes the watchdog verdict; unsent events and outbox files retry on the next run.
"""

from __future__ import annotations

import json
import os
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

CREDENTIAL = "discord_webhook"
HEARTBEAT_HOUR_UTC = 5  # 07:00 in Israel
MAX_CHARS = 1900  # Discord rejects content over 2,000 characters
MAX_OUTBOX_PER_RUN = 5

Sender = Callable[[str, str], None]


def webhook_url() -> str | None:
    cred_dir = os.environ.get("CREDENTIALS_DIRECTORY")
    if not cred_dir:
        return None
    path = Path(cred_dir) / CREDENTIAL
    if not path.is_file():
        return None
    return path.read_text().strip() or None


def post(url: str, text: str) -> None:
    body = json.dumps({"content": text[:MAX_CHARS], "allowed_mentions": {"parse": []}}).encode()
    req = urllib.request.Request(  # noqa: S310 - fixed https webhook from a root-owned credential
        url, data=body, method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "DiscordBot (algua-ops, 1)"},
    )
    with urllib.request.urlopen(req, timeout=15):  # noqa: S310
        pass


def summary(health: dict[str, Any]) -> str:
    day = health.get("last_24h") or {}
    parts = [
        f"{day.get('cycles', 0)} cycles/24h",
        f"{day.get('accepted', 0)} ideas",
        f"{health.get('candidates', 0)} candidates",
        f"screen {health.get('screen', '?')}",
        f"disk {health.get('disk_free_gb', '?')} GB free",
    ]
    head = "Funnel OK" if health.get("healthy") else "Funnel RED: " + ", ".join(health["flags"])
    return " · ".join([head, *parts])


def events(health: dict[str, Any], state: dict[str, Any], now: datetime) -> tuple[list[str], dict]:
    """Messages owed for this health reading, and the state to keep once they are sent."""
    flags = sorted(health.get("flags") or [])
    msgs = []
    prev = state.get("flags")
    if flags and flags != prev:
        last = health.get("last_cycle") or {}
        msgs.append(f"🔴 {summary(health)} · last cycle {last.get('age_min', '?')} min ago")
    elif not flags and prev:
        msgs.append(f"🟢 Recovered · {summary(health)}")
    today = now.date().isoformat()
    beat = state.get("heartbeat")
    if now.hour >= HEARTBEAT_HOUR_UTC and beat != today:
        msgs.append(f"Daily · {summary(health)}")
        beat = today
    return msgs, {"flags": flags, "heartbeat": beat}


def notify(base: Path, health: dict[str, Any], now: datetime | None = None,
           send: Sender = post, url: str | None = None) -> dict[str, Any]:
    url = url or webhook_url()
    if not url:
        return {"enabled": False}
    now = now or datetime.now(UTC)
    loop = base / "loop"
    state_path = loop / "ops-notify.json"
    outbox = loop / "outbox"
    outbox.mkdir(parents=True, exist_ok=True)
    state = json.loads(state_path.read_text()) if state_path.is_file() else {}
    msgs, new_state = events(health, state, now)
    sent = 0
    try:
        for m in msgs:
            send(url, m)
            sent += 1
        state_path.write_text(json.dumps(new_state))
        for f in sorted(outbox.glob("*.txt"))[:MAX_OUTBOX_PER_RUN]:
            text = f.read_text().strip()
            if text:
                send(url, text)
                sent += 1
            f.unlink()
    except Exception as exc:  # noqa: BLE001 - delivery must never change the watchdog verdict
        return {"enabled": True, "sent": sent, "error": f"{type(exc).__name__}: {exc}"[:200]}
    return {"enabled": True, "sent": sent}
