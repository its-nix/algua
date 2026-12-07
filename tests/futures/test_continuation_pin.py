import json
from dataclasses import replace
from datetime import timedelta

import pandas as pd
import pytest

from algua.data.store import DataStore
from algua.futures.continuation import evaluate
from algua.futures.continuation_pin import verified_fixture
from scripts.examples.futures_continuation import DAYS, SPLIT, fixture


@pytest.mark.parametrize("change", ["price", "volume", "source", "source_timestamp", "session"])
def test_in_memory_bars_must_match_pin(tmp_path, change):
    f = fixture(tmp_path, DAYS[0])
    first, *rest = f.bars
    changed = {
        "price": replace(first, high=first.high + 1),
        "volume": replace(first, volume=first.volume + 1),
        "source": replace(first, source="databento"),
        "source_timestamp": replace(first, source_timestamp=first.end),
        "session": replace(
            first,
            session=replace(first.session, closes_at=first.session.closes_at + timedelta(hours=1)),
        ),
    }[change]
    with pytest.raises(ValueError, match="supplied bars"):
        verified_fixture(replace(f, bars=(changed, *rest)))


def test_evaluator_rejects_same_length_persisted_price_change(tmp_path):
    fixtures = [fixture(tmp_path, day) for day in DAYS]
    f = fixtures[-1]
    payload = next((f.store_root / f.snapshot.data_path).rglob("*.parquet"))
    frame = pd.read_parquet(payload)
    frame.loc[0, "high"] += 1
    frame.to_parquet(payload, index=False)
    with pytest.raises(ValueError, match="persisted bars"):
        evaluate(fixtures, SPLIT)


def test_rejects_changed_pinned_raw_input(tmp_path):
    f = fixture(tmp_path, DAYS[0])
    raw = DataStore(f.store_root).get_snapshot(
        f.snapshot.metadata.source_metadata["input_snapshot_id"]
    )
    with (f.store_root / raw.data_path).open("ab") as stream:
        stream.write(b"\n")
    with pytest.raises(ValueError, match="source input"):
        verified_fixture(f)


def test_recomputes_pin_even_if_manifest_and_caller_agree(tmp_path):
    f = fixture(tmp_path, DAYS[0])
    manifest = f.store_root / "manifest.jsonl"
    records = [json.loads(line) for line in manifest.read_text().splitlines()]
    for record in records:
        if record["snapshot_id"] == f.snapshot.snapshot_id:
            record["source_metadata"]["instrument_id"] = "456"
    manifest.write_text("".join(json.dumps(record) + "\n" for record in records))
    forged = DataStore(f.store_root).get_snapshot(f.snapshot.snapshot_id)
    with pytest.raises(ValueError, match="metadata differs"):
        verified_fixture(replace(f, snapshot=forged))
