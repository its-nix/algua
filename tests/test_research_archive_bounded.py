"""Real local archive files on the write-once file store; fixture evidence grants no authority."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from algua.tracking.research_archive import (
    ArchiveReadError,
    LocalResearchArchive,
    archive_reference,
    research_archive_root,
)

MIB = 1024 * 1024
_CYCLE = "fixture-bounded"


def _canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False,
                      separators=(",", ":"), ensure_ascii=False).encode()


def _tree(root: Path) -> dict:
    """Every entry under root with its bytes and identity stamps; detects any write."""
    if not root.exists():
        return {}
    state = {}
    for path in sorted(root.rglob("*")):
        info = path.lstat()
        state[str(path.relative_to(root))] = (
            path.read_bytes() if path.is_file() and not path.is_symlink() else None,
            info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    return state


def _v1(receipt, run_id="0123456789abcdef0123456789abcdef"):
    """The legacy MLflow-era receipt for the same cycle and digest."""
    return {"schema_version": "research-memory-receipt/v1",
            "research_cycle_id": receipt["research_cycle_id"],
            "tracking_uri": "sqlite:////legacy/mlruns.db", "run_id": run_id,
            "sha256": receipt["sha256"],
            "reference": f"mlflow:{run_id}/public-evidence.json#sha256={receipt['sha256']}"}


def _rebind(receipt, digest):
    return {**receipt, "sha256": digest,
            "reference": archive_reference(receipt["research_cycle_id"], digest)}


@pytest.fixture
def archive_case(tmp_path):
    archive = LocalResearchArchive(research_archive_root(tmp_path / "data"))
    payload = {"schema_version": "research-memory/v1", "research_cycle_id": _CYCLE,
               "evidence_mode": "UNVERIFIED_WORKER", "authority": "none",
               "evaluations": [{"kind": "backtest", "metrics": {"total_return_is": -0.2}}]}
    receipt = archive.publish(payload)
    artifact = archive.root / _CYCLE / "public-evidence.json"
    return archive, payload, receipt, artifact


def test_publish_writes_one_canonical_file_and_a_pathless_v2_receipt(archive_case):
    archive, payload, receipt, artifact = archive_case
    raw = artifact.read_bytes()
    assert raw == _canonical(payload)
    assert receipt == {
        "schema_version": "research-memory-receipt/v2", "research_cycle_id": _CYCLE,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "reference": f"archive:{_CYCLE}/public-evidence.json#sha256={receipt['sha256']}"}
    assert archive.root == (archive.root.parent / "research-archive").resolve()
    assert sorted(p.name for p in archive.root.rglob("*")) == [_CYCLE, "public-evidence.json"]
    assert str(archive.root) not in json.dumps(receipt)
    assert archive.read(receipt) == payload


def test_receipt_survives_a_file_level_backup_and_restore_elsewhere(archive_case, tmp_path):
    archive, payload, receipt, _ = archive_case
    restored = tmp_path / "restored" / "research-archive"
    shutil.copytree(archive.root, restored)
    shutil.rmtree(archive.root)
    assert LocalResearchArchive(restored, existing_only=True).read(receipt) == payload


def test_republish_is_idempotent_and_different_bytes_are_immutable(archive_case):
    archive, payload, receipt, artifact = archive_case
    before = _tree(archive.root)
    assert archive.publish(payload) == receipt
    assert LocalResearchArchive(archive.root).publish(json.loads(json.dumps(payload))) == receipt
    assert _tree(archive.root) == before, "an identical republish rewrote the artifact"
    changed = {**payload, "evaluations": [{"kind": "backtest",
                                           "metrics": {"total_return_is": 0.9}}]}
    with pytest.raises(ValueError, match="immutable"):
        archive.publish(changed)
    assert _tree(archive.root) == before
    assert archive.read(receipt) == payload


@pytest.mark.parametrize("racer", ["different", "identical"])
def test_concurrent_publication_race_is_resolved_by_link_not_replace(
        archive_case, monkeypatch, racer):
    archive, payload, _, _ = archive_case
    value = {**payload, "research_cycle_id": "fixture-race"}
    target = archive.root / "fixture-race" / "public-evidence.json"
    other = _canonical({**value, "authority": "none", "worker_exit": 9})
    link, seen = os.link, []

    def racing(source, destination, *args, **kwargs):
        # A concurrent publisher lands its artifact between our existence check and link.
        seen.append(Path(destination))
        Path(destination).write_bytes(other if racer == "different" else _canonical(value))
        return link(source, destination, *args, **kwargs)

    monkeypatch.setattr(os, "link", racing)
    if racer == "different":
        with pytest.raises(ValueError, match="immutable"):
            archive.publish(value)
        assert target.read_bytes() == other, "the race winner's artifact was replaced"
    else:
        receipt = archive.publish(value)
        assert archive.read(receipt) == value
    assert seen == [target]
    assert sorted(p.name for p in target.parent.iterdir()) == ["public-evidence.json"], (
        "the private temporary file was left behind")


def test_valid_read_never_materializes_via_read_bytes_or_copies(archive_case, monkeypatch):
    archive, payload, receipt, _ = archive_case

    def forbidden(*args, **kwargs):
        raise AssertionError("artifact whole-file materialization is forbidden")

    monkeypatch.setattr(Path, "read_bytes", forbidden)
    monkeypatch.setattr(shutil, "copyfile", forbidden)
    assert archive.read(receipt) == payload


def test_oversized_real_artifact_refuses_before_any_body_read(archive_case, monkeypatch):
    from algua.tracking import bounded_local_read as bounded

    archive, _, receipt, artifact = archive_case
    with artifact.open("r+b") as stream:
        stream.truncate(16 * MIB + 1)
    monkeypatch.setattr(bounded.os, "read",
                        lambda *args: pytest.fail("oversized artifact body was read"))
    for existing_only in (False, True):
        with pytest.raises(ArchiveReadError) as failure:
            LocalResearchArchive(archive.root, existing_only=existing_only).read(receipt)
        assert failure.value.reason == "source_bytes_exceeded"


def test_oversized_publication_is_refused_without_writing(archive_case):
    archive, payload, _, _ = archive_case
    before = _tree(archive.root)
    value = {**payload, "research_cycle_id": "fixture-oversized", "padding": "x" * (16 * MIB)}
    with pytest.raises(ValueError, match="byte bound"):
        archive.publish(value)
    assert _tree(archive.root) == before


@pytest.mark.parametrize("fault", ["authority", "mode", "cycle-path", "cycle-type", "cycle-empty"])
def test_publish_refuses_authoritative_or_malformed_payloads_without_writing(archive_case, fault):
    archive, payload, _, _ = archive_case
    before = _tree(archive.root)
    value = {**payload, "research_cycle_id": "fixture-refused"}
    if fault == "authority":
        value["authority"] = "gate"
    elif fault == "mode":
        value["evidence_mode"] = "VERIFIED"
    else:
        value["research_cycle_id"] = {"cycle-path": "../escape", "cycle-type": 7,
                                      "cycle-empty": ""}[fault]
    with pytest.raises(ValueError):
        archive.publish(value)
    assert _tree(archive.root) == before
    assert not (archive.root.parent / "escape").exists()


def test_existing_only_reads_but_never_writes(archive_case):
    archive, payload, receipt, _ = archive_case
    before = _tree(archive.root)
    reader = LocalResearchArchive(archive.root, existing_only=True)
    assert reader.read(receipt) == payload
    assert reader.read(_v1(receipt)) == payload
    for value in (payload, {**payload, "research_cycle_id": "fixture-new-cycle"}):
        with pytest.raises(ArchiveReadError) as failure:
            reader.publish(value)
        assert failure.value.reason == "archive_store_unavailable"
    assert _tree(archive.root) == before


@pytest.mark.parametrize("existing_only", [False, True])
def test_missing_root_refuses_without_creating_it(tmp_path, archive_case, existing_only):
    _, _, receipt, _ = archive_case
    root = tmp_path / "never-created" / "research-archive"
    with pytest.raises(ArchiveReadError) as failure:
        LocalResearchArchive(root, existing_only=existing_only).read(receipt)
    assert failure.value.reason == "archive_store_unavailable"
    assert not root.parent.exists()


def test_missing_cycle_artifact_refuses_in_both_modes(archive_case):
    archive, _, receipt, artifact = archive_case
    artifact.unlink()
    for value in (receipt, _v1(receipt)):
        for existing_only in (False, True):
            with pytest.raises(ArchiveReadError) as failure:
                LocalResearchArchive(archive.root, existing_only=existing_only).read(value)
            assert failure.value.reason == "artifact_location_unsupported"


@pytest.mark.parametrize("root", ["sqlite:///tracking.db", "https://tracking.invalid", "mlruns"])
def test_uri_or_string_roots_are_refused_not_reinterpreted(tmp_path, monkeypatch, root):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ArchiveReadError) as failure:
        LocalResearchArchive(root)
    assert failure.value.reason == "archive_store_unavailable"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("run_id", ["Legacy_run-2026", "Legacy_α-2026",
                                    "0123456789abcdef0123456789abcdef"])
def test_legacy_v1_receipts_resolve_to_the_same_file_by_cycle(archive_case, run_id):
    archive, payload, receipt, _ = archive_case
    for existing_only in (False, True):
        assert LocalResearchArchive(archive.root, existing_only=existing_only).read(
            _v1(receipt, run_id)) == payload


def test_run_id_vocabulary_is_the_pinned_legacy_mlflow_validator():
    from algua.tracking.research_archive import valid_run_id

    # Pinned from MLflow 3.16.0 _validate_run_id (re.match with a `$` terminator, Unicode \w).
    expected = [(None, False), (1, False), (True, False), ("", False), ("_legacy", False),
                ("-legacy", False), ("αlegacy", False), ("legacy@run", False),
                ("legacy/run", False), ("a", True), ("Legacy_run-2026", True),
                ("Legacy_α-2026", True), ("a" * 256, True), ("a" * 257, False),
                ("legacy\n", True), ("legacy\n\n", False), ("legacy ", False)]
    for value, accepted in expected:
        assert valid_run_id(value) is accepted, repr(value)


def _malformed(receipt, fault):
    v1 = _v1(receipt)
    other = "f" * 64
    return {
        "not-a-dict": [receipt],
        "v2-extra-key": {**receipt, "tracking_uri": "x"},
        "v2-missing-key": {k: v for k, v in receipt.items() if k != "reference"},
        "v2-wrong-reference": {**receipt, "reference": "archive:wrong"},
        "v2-other-cycle-reference": {**receipt, "reference": archive_reference(
            "fixture-other", receipt["sha256"])},
        "v2-reference-digest": {**receipt, "reference": archive_reference(_CYCLE, other)},
        "v2-mlflow-reference": {**receipt, "reference": v1["reference"]},
        "unknown-schema": {**receipt, "schema_version": "research-memory-receipt/v3"},
        "uppercase-sha": _rebind(receipt, receipt["sha256"].upper()),
        "short-sha": _rebind(receipt, "a" * 63),
        "cycle-path": {**receipt, "research_cycle_id": "../" + _CYCLE},
        "cycle-type": {**receipt, "research_cycle_id": 1},
        "v1-missing-run": {k: v for k, v in v1.items() if k != "run_id"},
        "v1-bad-run": {**v1, "run_id": "legacy/run"},
        "v1-uri-type": {**v1, "tracking_uri": None},
        "v1-wrong-reference": {**v1, "reference": "mlflow:wrong"},
        "v1-archive-reference": {**v1, "reference": receipt["reference"]},
        "v1-extra-key": {**v1, "extra": 1},
    }[fault]


@pytest.mark.parametrize("fault", [
    "not-a-dict", "v2-extra-key", "v2-missing-key", "v2-wrong-reference",
    "v2-other-cycle-reference", "v2-reference-digest", "v2-mlflow-reference", "unknown-schema",
    "uppercase-sha", "short-sha", "cycle-path", "cycle-type", "v1-missing-run", "v1-bad-run",
    "v1-uri-type", "v1-wrong-reference", "v1-archive-reference", "v1-extra-key",
])
def test_receipt_shape_is_validated_before_any_file_access(archive_case, monkeypatch, fault):
    from algua.tracking import research_archive

    archive, _, receipt, _ = archive_case
    monkeypatch.setattr(research_archive, "read_local_file",
                        lambda *args, **kwargs: pytest.fail("malformed receipt reached a read"))
    for existing_only in (False, True):
        with pytest.raises(ArchiveReadError) as failure:
            LocalResearchArchive(archive.root, existing_only=existing_only).read(
                _malformed(receipt, fault))
        assert failure.value.reason == "receipt_invalid"


@pytest.mark.parametrize("change", ["sha", "envelope", "foreign-cycle", "truncated"])
def test_shared_verification_refusals_apply_to_both_read_modes_and_receipts(
        archive_case, change):
    archive, payload, receipt, artifact = archive_case
    if change == "sha":
        artifact.write_text(json.dumps(payload))
        expected = "artifact_integrity_mismatch"
    elif change == "truncated":
        artifact.write_bytes(artifact.read_bytes()[:-1])
        expected = "artifact_integrity_mismatch"
    else:
        changed = ({**payload, "authority": "gate"} if change == "envelope"
                   else {**payload, "research_cycle_id": "fixture-other"})
        raw = _canonical(changed)
        artifact.write_bytes(raw)
        receipt = _rebind(receipt, hashlib.sha256(raw).hexdigest())
        expected = "artifact_payload_invalid"
    for value in (receipt, _v1(receipt)):
        for existing_only in (False, True):
            with pytest.raises(ArchiveReadError) as failure:
                LocalResearchArchive(archive.root, existing_only=existing_only).read(value)
            assert failure.value.reason == expected


@pytest.mark.parametrize("fault", ["leaf-symlink", "cycle-symlink", "fifo", "directory"])
def test_linked_or_non_regular_artifacts_refuse_read_and_publish(archive_case, tmp_path, fault):
    archive, payload, receipt, artifact = archive_case
    raw = artifact.read_bytes()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "public-evidence.json").write_bytes(raw)
    if fault == "leaf-symlink":
        artifact.unlink()
        artifact.symlink_to(elsewhere / "public-evidence.json")
    elif fault == "cycle-symlink":
        shutil.rmtree(artifact.parent)
        artifact.parent.symlink_to(elsewhere, target_is_directory=True)
    elif fault == "fifo":
        artifact.unlink()
        os.mkfifo(artifact)
    else:
        artifact.unlink()
        artifact.mkdir()
    for existing_only in (False, True):
        with pytest.raises(ArchiveReadError) as failure:
            LocalResearchArchive(archive.root, existing_only=existing_only).read(receipt)
        assert failure.value.reason == "artifact_location_unsupported"
    with pytest.raises(ArchiveReadError) as failure:
        archive.publish(payload)
    assert failure.value.reason == "artifact_location_unsupported"
    assert (elsewhere / "public-evidence.json").read_bytes() == raw


def test_actual_archive_read_accepts_16mib_and_shared_32mib_exactly(archive_case):
    from algua.tracking.bounded_local_read import ReadBudget

    archive, payload, _, _ = archive_case
    receipts = []
    for cycle in ("fixture-large-one", "fixture-large-two"):
        value = {**payload, "research_cycle_id": cycle, "padding": ""}
        value["padding"] = "x" * (16 * MIB - len(_canonical(value)))
        receipts.append(archive.publish(value))
    reader = LocalResearchArchive(archive.root, existing_only=True)
    budget = ReadBudget(32 * MIB)
    for receipt in receipts:
        assert reader.read(receipt, budget=budget)["authority"] == "none"
    assert budget.used_bytes == 32 * MIB and budget.remaining_bytes == 0
    with pytest.raises(ArchiveReadError) as failure:
        reader.read(receipts[0], budget=budget)
    assert failure.value.reason == "source_bytes_exceeded"


@pytest.mark.parametrize("fault", ["duplicate", "nonfinite", "overflow"])
def test_matching_sha_does_not_admit_non_strict_json(archive_case, fault):
    archive, payload, receipt, artifact = archive_case
    text = json.dumps(payload)
    if fault == "duplicate":
        text = '{"authority":"none",' + text[1:]
    else:
        text = '{"invalid_number":' + ("NaN" if fault == "nonfinite" else "1e999") + ',' + text[1:]
    raw = text.encode()
    artifact.write_bytes(raw)
    receipt = _rebind(receipt, hashlib.sha256(raw).hexdigest())
    for existing_only in (False, True):
        with pytest.raises(ArchiveReadError) as failure:
            LocalResearchArchive(archive.root, existing_only=existing_only).read(receipt)
        assert failure.value.reason == "artifact_payload_invalid"


def test_archive_module_imports_no_mlflow(tmp_path):
    program = ("import sys; import algua.tracking.research_archive; "
               "loaded = sorted(m for m in sys.modules if m == 'mlflow' "
               "or m.startswith('mlflow.')); print(loaded)")
    completed = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True,
                               timeout=60, cwd=Path(__file__).resolve().parents[1])
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "[]"


@pytest.mark.parametrize("size", [256 * 1024, 16 * MIB])
def test_local_reader_exact_bounds_and_capped_reads(tmp_path, monkeypatch, size):
    from algua.tracking import bounded_local_read as bounded

    path = tmp_path / "exact"
    path.write_bytes(b"x" * size)
    budget = bounded.ReadBudget(size)
    read, requests = os.read, []

    def observed(fd, count):
        requests.append(count)
        return read(fd, count)

    monkeypatch.setattr(bounded.os, "read", observed)
    raw = bounded.read_local_file(path, root=tmp_path, max_bytes=size, budget=budget)
    assert raw == b"x" * size
    assert budget.used_bytes == size and budget.remaining_bytes == 0
    assert max(requests) <= 64 * 1024 and sum(requests) == size


@pytest.mark.parametrize("cap", [256 * 1024, 16 * MIB])
def test_oversize_local_file_has_no_body_read(tmp_path, monkeypatch, cap):
    from algua.tracking import bounded_local_read as bounded

    path = tmp_path / "oversized"
    with path.open("wb") as stream:
        stream.truncate(cap + 1)
    budget = bounded.ReadBudget(32 * MIB)

    def forbidden(*args):
        raise AssertionError("oversized source body was read")

    monkeypatch.setattr(bounded.os, "read", forbidden)
    with pytest.raises(bounded.LocalReadError) as failure:
        bounded.read_local_file(path, root=tmp_path, max_bytes=cap, budget=budget)
    assert failure.value.reason == "source_bytes_exceeded" and budget.used_bytes == 0


def test_aggregate_budget_stops_before_next_artifact_body(tmp_path, monkeypatch):
    from algua.tracking import bounded_local_read as bounded

    path = tmp_path / "artifact"
    path.write_bytes(b"x" * (16 * MIB))
    budget = bounded.ReadBudget(32 * MIB)
    for _ in range(2):
        assert len(bounded.read_local_file(path, root=tmp_path, max_bytes=16 * MIB,
                                          budget=budget)) == 16 * MIB
    monkeypatch.setattr(bounded.os, "read", lambda *args: pytest.fail("aggregate cap was exceeded"))
    with pytest.raises(bounded.LocalReadError) as failure:
        bounded.read_local_file(path, root=tmp_path, max_bytes=16 * MIB, budget=budget)
    assert failure.value.reason == "source_bytes_exceeded" and budget.used_bytes == 32 * MIB


@pytest.mark.parametrize("fault", ["short", "grow", "replace"])
def test_changed_sources_refuse_without_retry(tmp_path, monkeypatch, fault):
    from algua.tracking import bounded_local_read as bounded

    path = tmp_path / "changing"
    original = b"x" * (128 * 1024)
    path.write_bytes(original)
    read, changed = os.read, []

    def modify(fd, count):
        result = read(fd, count)
        if not changed:
            changed.append(True)
            if fault == "short":
                path.write_bytes(b"short")
            elif fault == "grow":
                with path.open("ab") as stream:
                    stream.write(b"growth")
            else:
                path.rename(tmp_path / "old")
                path.write_bytes(original)
        return result

    monkeypatch.setattr(bounded.os, "read", modify)
    with pytest.raises(bounded.LocalReadError) as failure:
        bounded.read_local_file(path, root=tmp_path, max_bytes=16 * MIB)
    assert failure.value.reason == "artifact_changed"


@pytest.mark.parametrize("fault", ["leaf", "parent", "fifo", "outside", "root-link"])
def test_link_nonregular_and_out_of_root_sources_refuse(tmp_path, fault):
    from algua.tracking import bounded_local_read as bounded

    root = tmp_path / "root"
    root.mkdir()
    target = root / "target"
    target.write_bytes(b"fixture")
    path = root / "file"
    if fault == "leaf":
        path.symlink_to(target)
    elif fault == "parent":
        (root / "directory").mkdir()
        (root / "directory/file").write_bytes(b"fixture")
        (root / "linked").symlink_to(root / "directory", target_is_directory=True)
        path = root / "linked/file"
    elif fault == "fifo":
        os.mkfifo(path)
    elif fault == "outside":
        path = tmp_path / "foreign"
        path.write_bytes(b"fixture")
    else:
        (tmp_path / "root-link").symlink_to(root, target_is_directory=True)
        root = tmp_path / "root-link"
        path = root / "target"
    with pytest.raises(bounded.LocalReadError) as failure:
        bounded.read_local_file(path, root=root, max_bytes=16 * MIB)
    assert failure.value.reason == "artifact_location_unsupported"
