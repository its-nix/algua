from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from threading import Barrier, Event

import pytest

from algua.data.store import DataStore
from algua.futures.prices import import_fixture
from tests.futures.test_prices import AS_OF, DAY, IB, IB_HEADER, SESSION, SPLIT

SEALED = replace(SPLIT, validation_start=DAY - timedelta(days=1), sealed_start=DAY)
TRAIN = replace(
    SPLIT, validation_start=DAY + timedelta(days=1), sealed_start=DAY + timedelta(days=2)
)


@pytest.fixture
def export(tmp_path):
    path = tmp_path / "ib.csv"
    path.write_text(IB_HEADER + IB)
    return path


def ingest(root, export, plan):
    return import_fixture(root, export, "ibkr", SESSION, SESSION.contract, AS_OF, plan)


@pytest.mark.parametrize("legacy", [False, True])
def test_same_source_cannot_be_relabelled_and_original_pin_is_reusable(tmp_path, export, legacy):
    root = tmp_path / "prices"
    first = ingest(root, export, SEALED)
    if legacy:
        (root / "partition-dates").unlink()
    for conflict in (TRAIN, replace(SEALED, end=SEALED.end + timedelta(days=1))):
        with pytest.raises(ValueError, match="partition plan"):
            ingest(root, export, conflict)
    assert not (root / "train").exists()
    assert ingest(root, export, SEALED).snapshot == first.snapshot
    assert (root / "partition-dates").is_file()
    assert len(DataStore(root / "sealed").list_snapshots()) == 2


def test_inconsistent_legacy_partitions_refuse_both_plans(tmp_path, export):
    first, second = tmp_path / "first", tmp_path / "second"
    ingest(first, export, TRAIN)
    ingest(second, export, SEALED)
    (second / "sealed").rename(first / "sealed")
    (first / "partition-dates").unlink()
    for plan in (TRAIN, SEALED):
        with pytest.raises(ValueError, match="partition plan"):
            ingest(first, export, plan)
    assert not (first / "partition-dates").exists()


@pytest.mark.parametrize(
    "fail_at,legacy", [("ingest_file", False), ("ingest_bars", False), ("ingest_bars", True)]
)
def test_partial_import_keeps_its_binding(tmp_path, export, monkeypatch, fail_at, legacy):
    root = tmp_path / "prices"

    def fail(*args, **kwargs):
        raise OSError("fixture write failed")

    with monkeypatch.context() as patch:
        patch.setattr(DataStore, fail_at, fail)
        with pytest.raises(OSError, match="fixture write failed"):
            ingest(root, export, SEALED)
    if legacy:
        (root / "partition-dates").unlink()  # Only the original raw manifest survived.
    with pytest.raises(ValueError, match="partition plan"):
        ingest(root, export, TRAIN)
    assert not (root / "train").exists()
    ingest(root, export, SEALED)
    assert len(DataStore(root / "sealed").list_snapshots()) == 2


def test_unpublished_sealed_import_already_excludes_train(tmp_path, export, monkeypatch):
    root = tmp_path / "prices"
    waiting, resume = Event(), Event()
    original = DataStore.ingest_file

    def pause_sealed(store, **kwargs):
        if store.data_dir.name == "sealed":
            waiting.set()
            assert resume.wait(10)
        return original(store, **kwargs)

    monkeypatch.setattr(DataStore, "ingest_file", pause_sealed)
    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(ingest, root, export, SEALED)
        try:
            assert waiting.wait(10)
            with pytest.raises(ValueError, match="partition plan"):
                ingest(root, export, TRAIN)
            assert not (root / "train").exists()
        finally:
            resume.set()
        pending.result()


@pytest.mark.parametrize("other", [SEALED, TRAIN])
def test_concurrent_first_imports(tmp_path, export, other):
    root = tmp_path / "prices"
    start = Barrier(2)

    def attempt(plan):
        start.wait(timeout=10)
        try:
            return ingest(root, export, plan).snapshot
        except ValueError as exc:
            assert "partition plan" in str(exc)
            return None

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(attempt, [SEALED, other]))
    winners = [rec for rec in results if rec is not None]
    assert len(winners) == (2 if other == SEALED else 1)
    assert len({rec.snapshot_id for rec in winners}) == 1
    label = winners[0].metadata.source_metadata["partition"]
    assert {p.name for p in root.iterdir() if p.is_dir()} == {label}
    assert len(DataStore(root / label).list_snapshots()) == 2
