import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from algua.cli.futures_cmd import futures_app
from algua.contracts.canonical import canonical_json
from algua.futures import member_observation, offline_desk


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
