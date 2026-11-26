"""Resolve H4 scoring inputs from their H2 content-addressed session pins."""

from datetime import date, datetime, timedelta
from decimal import Decimal

from algua.data.files import logical_bars_hash, sha256_file
from algua.data.models import Dataset
from algua.data.store import DataStore
from algua.futures.market import MarketSession, MESContract, MinuteBar
from algua.futures.prices import PriceFixture
from algua.provenance.snapshot import compute_snapshot_id


def verified_fixture(fixture: PriceFixture) -> PriceFixture:
    if fixture.store_root is None:
        raise ValueError("H4 requires a persisted H2 fixture")
    store = DataStore(fixture.store_root)
    pin = store.get_snapshot(fixture.snapshot.snapshot_id)
    if (
        pin != fixture.snapshot
        or compute_snapshot_id(pin.metadata, pin.content_hash) != pin.snapshot_id
    ):
        raise ValueError("H2 snapshot metadata differs from pin")

    meta = pin.metadata.source_metadata or {}
    raw = store.get_snapshot(meta["input_snapshot_id"])
    if (
        raw.dataset != Dataset.MES_HISTORY_INPUT
        or compute_snapshot_id(raw.metadata, raw.content_hash) != raw.snapshot_id
        or raw.content_hash != meta["input_sha256"]
        or sha256_file(store.data_dir / raw.data_path) != raw.content_hash
    ):
        raise ValueError("H2 source input differs from pin")

    frame = store.read_bars(pin.snapshot_id).rename_axis("ts").reset_index()
    if len(frame) != pin.row_count or logical_bars_hash(frame) != pin.content_hash:
        raise ValueError("H2 persisted bars differ from pin")

    contract = MESContract(
        meta["selected_contract"],
        date.fromisoformat(meta["selected_expiry"]),
        date.fromisoformat(meta["selected_roll_date"]),
    )
    session = MarketSession(
        date.fromisoformat(meta["trade_date"]),
        datetime.fromisoformat(meta["opens_at"]),
        datetime.fromisoformat(meta["closes_at"]),
        contract,
    )
    if (
        pin.symbols != (contract.symbol,)
        or not frame["symbol"].eq(contract.symbol).all()
        or meta["expiry"] != meta["selected_expiry"]
        or meta["roll_date"] != meta["selected_roll_date"]
    ):
        raise ValueError("H4 requires bars for the pinned selected outright")
    bars = []
    for row in frame.itertuples(index=False):
        start = row.ts.to_pydatetime()
        bars.append(
            MinuteBar(
                session,
                contract,
                start,
                start + timedelta(minutes=1),
                pin.provider,
                start,
                Decimal(row.open),
                Decimal(row.high),
                Decimal(row.low),
                Decimal(row.close),
                int(row.volume),
            )
        )
    pinned_bars = tuple(bars)
    if pinned_bars != fixture.bars:
        raise ValueError("supplied bars differ from H2 pin")
    return PriceFixture(pin, pinned_bars, fixture.store_root)
