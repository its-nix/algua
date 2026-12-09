"""Ops Discord notifications over invented health readings (no network, no licensed data)."""

import json
from datetime import UTC, datetime

from algua.futures import ops_notify

MORNING = datetime(2026, 12, 9, 6, 0, tzinfo=UTC)
NIGHT = datetime(2026, 12, 9, 2, 0, tzinfo=UTC)
URL = "https://discord.invalid/api/webhooks/1/x"


def _health(flags=()):
    return {"healthy": not flags, "flags": list(flags), "disk_free_gb": 26.3, "screen": "v1",
            "candidates": 0, "last_24h": {"cycles": 52, "accepted": 260},
            "last_cycle": {"age_min": 75}}


class Box:
    def __init__(self, fail_after=None):
        self.sent, self.fail_after = [], fail_after

    def __call__(self, url, text):
        if self.fail_after is not None and len(self.sent) >= self.fail_after:
            raise OSError("discord down")
        self.sent.append(text)


def test_disabled_without_credential(tmp_path, monkeypatch):
    monkeypatch.delenv("CREDENTIALS_DIRECTORY", raising=False)
    assert ops_notify.notify(tmp_path, _health(), MORNING, send=Box()) == {"enabled": False}


def test_webhook_read_from_systemd_credential(tmp_path, monkeypatch):
    (tmp_path / "discord_webhook").write_text(URL + "\n")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    assert ops_notify.webhook_url() == URL


def test_red_alert_once_then_recovery(tmp_path):
    box = Box()
    ops_notify.notify(tmp_path, _health(["worker_stalled"]), NIGHT, send=box, url=URL)
    ops_notify.notify(tmp_path, _health(["worker_stalled"]), NIGHT, send=box, url=URL)
    assert len(box.sent) == 1 and box.sent[0].startswith("🔴 Funnel RED: worker_stalled")
    ops_notify.notify(tmp_path, _health(), NIGHT, send=box, url=URL)
    assert len(box.sent) == 2 and box.sent[1].startswith("🟢 Recovered")


def test_heartbeat_once_per_day_after_hour(tmp_path):
    box = Box()
    ops_notify.notify(tmp_path, _health(), NIGHT, send=box, url=URL)
    assert box.sent == []
    ops_notify.notify(tmp_path, _health(), MORNING, send=box, url=URL)
    ops_notify.notify(tmp_path, _health(), MORNING, send=box, url=URL)
    assert len(box.sent) == 1 and box.sent[0].startswith("Daily · Funnel OK · 52 cycles/24h")


def test_outbox_sent_in_order_and_deleted(tmp_path):
    outbox = tmp_path / "loop" / "outbox"
    outbox.mkdir(parents=True)
    (outbox / "b.txt").write_text("second")
    (outbox / "a.txt").write_text("first")
    (outbox / "c.tmp").write_text("still being written")
    box = Box()
    out = ops_notify.notify(tmp_path, _health(), NIGHT, send=box, url=URL)
    assert box.sent == ["first", "second"] and out == {"enabled": True, "sent": 2}
    assert [f.name for f in outbox.iterdir()] == ["c.tmp"]


def test_failed_post_keeps_state_and_outbox_for_retry(tmp_path):
    outbox = tmp_path / "loop" / "outbox"
    outbox.mkdir(parents=True)
    (outbox / "a.txt").write_text("report")
    out = ops_notify.notify(tmp_path, _health(["disk_low"]), NIGHT, send=Box(fail_after=0),
                            url=URL)
    assert out["enabled"] and out["sent"] == 0 and "discord down" in out["error"]
    assert not (tmp_path / "loop" / "ops-notify.json").exists()
    assert (outbox / "a.txt").exists()
    box = Box()
    ops_notify.notify(tmp_path, _health(["disk_low"]), NIGHT, send=box, url=URL)
    assert box.sent[0].startswith("🔴") and box.sent[1] == "report"
    assert json.loads((tmp_path / "loop" / "ops-notify.json").read_text())["flags"] == ["disk_low"]


def test_post_truncates_and_disables_mentions(monkeypatch):
    seen = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout):
        seen["body"] = json.loads(req.data)
        return Resp()

    monkeypatch.setattr(ops_notify.urllib.request, "urlopen", fake_urlopen)
    ops_notify.post(URL, "x" * 5000)
    assert len(seen["body"]["content"]) == ops_notify.MAX_CHARS
    assert seen["body"]["allowed_mentions"] == {"parse": []}
