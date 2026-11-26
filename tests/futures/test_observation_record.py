import hashlib
import json
import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner

from algua.cli.futures_cmd import futures_app
from algua.contracts.canonical import canonical_json
from algua.futures import member_observation, observation_record, offline_desk


def command(*args, success=True):
    result = CliRunner().invoke(futures_app, list(map(str, args)))
    assert result.exit_code == (0 if success else 1), result.output
    payload = json.loads(result.stdout)
    assert payload["ok"] is success
    return payload


def test_fresh_process_round_trip_retains_busy_inputs_and_exact_retry(tmp_path):
    path = tmp_path / "session"
    observed = command("synthetic-observe", "--save", path)
    assert [m["executor"] for m in observed["minutes"][:3]] == ["staged", "exposure", "exposure"]
    assert [m["replay"] for m in observed["minutes"][:3]] == ["expired", "exposure", "exposure"]
    ledger = observed["accounting"]
    assert ledger["complete"]
    assert ledger["scheduled_desk_overhead_cents"] == 750
    assert ledger["executable_desk_net_cents"] == -750
    episodes = ledger["modeled_member_episodes"]
    assert len(episodes) == 6
    assert all(
        e["outcome"] == "expired" and e["net_cents"] == e["fee_cents"] == 0 for e in episodes
    )
    original = path.read_bytes()
    capture = json.loads(original)["inputs"]
    assert capture["members"] == [list(m) for m in offline_desk.MEMBERS]
    for minute, batch in zip(observed["minutes"], capture["batches"], strict=True):
        assert minute["complete"] and len(minute["members"]) == 2
        assert batch["members"] == minute["members"]
        assert batch["available_at"] == minute["available_at"]
        assert batch["bar"]["contract"] == batch["bar"]["session"]["contract"]
        assert batch["bar"]["contract"]["symbol"] == "MESM2026"
        assert "replay" not in batch and "executor" not in batch
        for reply in minute["members"]:
            assert bytes.fromhex(reply["stdout_hex"]).endswith(b"\n")
    child = subprocess.run(
        [
            Path(sys.executable).with_name("algua"),
            "futures",
            "synthetic-replay",
            path,
            "--save",
            path,
        ],
        check=True,
        capture_output=True,
    )
    for minute in observed["minutes"]:
        del minute["executor"]
    assert json.loads(child.stdout) == observed
    assert path.read_bytes() == original
    # A new measurement has different receipt times and cannot replace the first.
    command("synthetic-observe", "--save", path, success=False)
    assert path.read_bytes() == original


def test_partial_stdout_is_preserved_but_cannot_win(tmp_path, monkeypatch):
    path = tmp_path / "partial"
    run = member_observation._run

    def fail_primary(request):
        stdout = run(request)
        if json.loads(request)["member"] == "primary":
            # Even a fully parseable proposal from a failed process is incomplete.
            raise subprocess.CalledProcessError(1, "fixture", output=stdout)
        return stdout

    monkeypatch.setattr(member_observation, "_run", fail_primary)
    observed = command("synthetic-observe", "--save", path)
    monkeypatch.setattr(member_observation, "_run", lambda _: pytest.fail("worker reran"))
    replayed = command("synthetic-replay", path)
    ledger = replayed["accounting"]
    assert not ledger["complete"]
    assert ledger["executable_desk_net_cents"] is None
    assert [e["member"] for e in ledger["modeled_member_episodes"]] == ["secondary"] * 3
    assert all(e["desk"] == "missing_proposal" for e in ledger["modeled_member_episodes"])
    for i in range(3):
        row = replayed["minutes"][i]
        assert observed["minutes"][i]["executor"] == row["replay"] == "missing_proposal"
        assert row["replay_member"] is None and not row["complete"]
        failed, good = row["members"]
        assert not failed["complete"] and good["complete"]
        assert bytes.fromhex(failed["stdout_hex"]).endswith(b"\n")
        assert good["stdout_hex"]


def test_damaged_or_incompatible_capture_cannot_replay_or_be_replaced(tmp_path, monkeypatch):
    path = tmp_path / "capture"
    command("synthetic-observe", "--save", path)
    original = path.read_bytes()
    copy = tmp_path / "copy"
    copy.write_bytes(original)
    for field, value in (("complete", False), ("replay", "flat")):
        record = json.loads(original)
        record["inputs"]["batches"][0][field] = value
        record["sha256"] = hashlib.sha256(canonical_json(record["inputs"]).encode()).hexdigest()
        damaged = canonical_json(record).encode()
        path.write_bytes(damaged)
        command("synthetic-replay", path, success=False)
        command("synthetic-replay", copy, "--save", path, success=False)
        assert path.read_bytes() == damaged
    # A plausible alteration to a member's actual bytes still invalidates the digest.
    record = json.loads(original)
    record["inputs"]["batches"][1]["members"][0]["stdout_hex"] += "0a"
    path.write_bytes(canonical_json(record).encode())
    command("synthetic-replay", path, success=False)
    path.write_bytes(original[:-10])
    command("synthetic-replay", path, success=False)
    monkeypatch.setattr(offline_desk, "MEMBERS", tuple(reversed(offline_desk.MEMBERS)))
    command("synthetic-replay", copy, success=False)


def test_publication_survives_writer_death_and_exact_retry(tmp_path):
    source = tmp_path / "source"
    dest = tmp_path / "dest"
    command("synthetic-observe", "--save", source)
    # Kill an actual replay publisher on each side of its atomic rename.
    script = """
import os, sys
from algua.cli.main import main
from algua.primitives import atomic_io
replace = os.replace
phase = sys.argv.pop(1)
def crash(src, dst):
    if os.fspath(dst) != sys.argv[-1]:
        return replace(src, dst)
    if phase == "after":
        replace(src, dst)
    os._exit(51)
atomic_io.os.replace = crash
main()
"""
    for phase in ("before", "after"):
        child = subprocess.run(
            [
                sys.executable,
                "-c",
                script,
                phase,
                "futures",
                "synthetic-replay",
                source,
                "--save",
                dest,
            ]
        )
        assert child.returncode == 51
        assert dest.exists() == (phase == "after")
    assert dest.read_bytes() == source.read_bytes()
    assert command("synthetic-replay", source, "--save", dest) == command("synthetic-replay", dest)


def test_opposing_busy_episodes_recompute_h3_costs_in_fresh_process(tmp_path, monkeypatch):
    from algua.futures import observation_smoke
    from algua.futures.market import MES_TICK_SIZE

    fixture = observation_smoke.fixture_bar

    def prices(session, start):
        bar = fixture(session, start)
        # Three decisions precede this move. Both sides trade through their limits
        # and stops. Only the first primary proposal occupies the executable slot.
        if start == session.entry_cutoff - timedelta(minutes=1):
            return replace(
                bar,
                open=24020 * MES_TICK_SIZE,
                high=24020 * MES_TICK_SIZE,
                low=23980 * MES_TICK_SIZE,
            )
        return bar

    monkeypatch.setattr(observation_smoke, "fixture_bar", prices)
    path = tmp_path / "overlap"
    ledger = command("synthetic-observe", "--save", path)["accounting"]
    episodes = ledger["modeled_member_episodes"]
    assert [(e["side"], e["desk"]) for e in episodes] == [
        ("long", "selected"),
        ("short", "priority"),
        ("long", "exposure"),
        ("short", "exposure"),
        ("long", "exposure"),
        ("short", "exposure"),
    ]
    assert len({e["episode"] for e in episodes}) == 6
    for episode in episodes:
        assert episode["outcome"] == "stop"
        loss_ticks = 17 if episode["side"] == "long" else 21  # short gaps through its stop
        assert episode["gross_cents"] == -loss_ticks * 125
        assert episode["fee_cents"] == 120
        assert episode["net_cents"] == -loss_ticks * 125 - 120
    assert ledger["desk_before_overhead_cents"] == -2245
    assert ledger["executable_desk_net_cents"] == -2995
    child = subprocess.run(
        [Path(sys.executable).with_name("algua"), "futures", "synthetic-replay", path],
        check=True,
        capture_output=True,
    )
    assert json.loads(child.stdout)["accounting"] == ledger


def test_complete_flat_session_charges_only_scheduled_overhead(tmp_path, monkeypatch):
    def flat(request):
        obj = json.loads(request)
        return json.dumps(
            {
                "version": 1,
                "contract": obj["contract"],
                "episode": obj["episode"],
                "side": "flat",
            }
        ).encode()

    monkeypatch.setattr(member_observation, "_run", flat)
    path = tmp_path / "idle"
    command("synthetic-observe", "--save", path)
    ledger = command("synthetic-replay", path)["accounting"]
    assert ledger["complete"] and ledger["modeled_member_episodes"] == []
    assert ledger["desk_before_overhead_cents"] == 0
    assert ledger["executable_desk_net_cents"] == -750


def test_unresolved_skipped_fill_preserves_completed_episodes(tmp_path, monkeypatch):
    from algua.futures import observation_smoke
    from algua.futures.market import MES_TICK_SIZE

    fixture = observation_smoke.fixture_bar

    def prices(session, start):
        bar = fixture(session, start)
        return replace(bar, high=24001 * MES_TICK_SIZE) if bar.end == session.entry_expiry else bar

    monkeypatch.setattr(observation_smoke, "fixture_bar", prices)
    path = tmp_path / "missing_exit"
    command("synthetic-observe", "--save", path)
    replayed = command("synthetic-replay", path)
    ledger = replayed["accounting"]
    assert not ledger["complete"] and ledger["executable_desk_net_cents"] is None
    assert [(e["outcome"], e["net_cents"]) for e in ledger["modeled_member_episodes"]] == [
        ("expired", 0),
        ("incomplete", None),
    ] * 3
    entry_minute = datetime.fromisoformat(replayed["minutes"][-2]["close"])
    for episode in ledger["modeled_member_episodes"][1::2]:
        assert episode["entry"] == {"minute": str(entry_minute), "ticks": 24000}
        assert episode["fee_cents"] == 60
        assert episode["exit"] is episode["gross_cents"] is None

    # The same missing exit on the selected path still blocks the desk replay.
    capture = observation_record.load(path)
    assert capture.original_policy is not None
    batches = capture.batches
    last = batches[-1]
    selected_fill = replace(last.bar, low=23999 * MES_TICK_SIZE)
    selected_path = tmp_path / "selected_missing_exit"
    observation_record.save(
        selected_path, (*batches[:-1], replace(last, bar=selected_fill)), capture.original_policy
    )
    refused = command("synthetic-replay", selected_path, success=False)
    assert "missing or out-of-order episode minute" in refused["error"]


@pytest.mark.parametrize("defect", ["late", "failed", "invalid"])
def test_saved_cutoff_reply_affects_observation_completeness(tmp_path, defect):
    original = tmp_path / "original"
    healthy = command("synthetic-observe", "--save", original)
    capture = observation_record.load(original)
    assert capture.original_policy is not None
    batches = capture.batches
    cutoff = next(
        i for i, batch in enumerate(batches) if batch.bar.end == batch.bar.session.entry_cutoff
    )
    batch = batches[cutoff]
    reply, peer = batch.members
    if defect == "late":
        reply = replace(reply, available_at=batch.bar.end + timedelta(minutes=1))
    elif defect == "failed":
        reply = replace(reply, complete=False)
    else:
        reply = replace(reply, stdout=b"invalid")
    changed = replace(
        batch, members=(reply, peer), available_at=max(batch.available_at, reply.available_at)
    )
    path = tmp_path / "cutoff"
    observation_record.save(
        path, (*batches[:cutoff], changed, *batches[cutoff + 1 :]), capture.original_policy
    )
    replayed = command("synthetic-replay", path)
    assert replayed["minutes"][cutoff]["replay"] == "entry_cutoff"
    ledger = replayed["accounting"]
    assert not ledger["complete"]
    assert ledger["modeled_member_episodes"] == healthy["accounting"]["modeled_member_episodes"]
    assert ledger["executable_desk_net_cents"] is None
