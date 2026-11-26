"""Offline, single-session MES fixtures. Real Databento/IBKR overlap is pending.

Databento uses the MES history importer's GLBX.MDP3 pretty-price CSV. The IBKR
fixture flattens contract details, historical TRADES request and BarData fields
into CSV rows. Its date field is a UTC epoch-second minute start (formatDate=2).
"""

import csv
import re
import shutil
from dataclasses import astuple, dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import pandas as pd

from algua.contracts.types import DataProvider
from algua.data.mes_history import _normalize, _read_csv
from algua.data.models import Dataset, SnapshotRecord
from algua.data.store import DataStore
from algua.futures.market import MarketSession, MESContract, MinuteBar, closed_minute_cutoff

_MINUTE = timedelta(minutes=1)
_OHLC = ("open", "high", "low", "close")
_VALUES = (*_OHLC, "volume")


@dataclass(frozen=True)
class PartitionDates:
    """Frozen half-open exchange-date ranges, supplied by the fixture owner."""

    train_start: date
    validation_start: date
    sealed_start: date
    end: date

    def __post_init__(self) -> None:
        if not self.train_start < self.validation_start < self.sealed_start < self.end:
            raise ValueError("partition dates must be strictly increasing")

    def partition(self, day: date) -> str:
        if not self.train_start <= day < self.end:
            raise ValueError("trade date outside declared partitions")
        if day >= self.sealed_start:
            return "sealed"
        return "validation" if day >= self.validation_start else "train"


@dataclass(frozen=True)
class PriceFixture:
    snapshot: SnapshotRecord
    bars: tuple[MinuteBar, ...]
    store_root: Path | None = None


def read_decision_bars(
    provider: DataProvider, contract: MESContract, start: datetime, decision_time: datetime
) -> pd.DataFrame:
    """Read completed MES minutes from a pinned, UTC minute-start-labeled snapshot."""
    cutoff = closed_minute_cutoff(decision_time)
    return provider.get_bars([contract.symbol], start, cutoff, "1m")


def _databento(
    path: Path, session: MarketSession, contract: MESContract, as_of: datetime
) -> tuple[str, list[MinuteBar]]:
    export = _read_csv(path)
    frame = _normalize(export, contract.contract_month, as_of)
    bars = []
    for row in frame.itertuples(index=False):
        start = row.ts.to_pydatetime()
        bars.append(
            MinuteBar(
                session,
                contract,
                start,
                start + _MINUTE,
                "databento",
                start,
                Decimal(str(row.open)),
                Decimal(str(row.high)),
                Decimal(str(row.low)),
                Decimal(str(row.close)),
                int(row.volume),
            )
        )
    return export["instrument_id"].iat[0], bars


def _ibkr(path: Path, session: MarketSession, contract: MESContract) -> tuple[str, list[MinuteBar]]:
    expected = {
        "secType": "FUT",
        "symbol": "MES",
        "exchange": "CME",
        "currency": "USD",
        "lastTradeDateOrContractMonth": contract.expiry.strftime("%Y%m%d"),
        "whatToShow": "TRADES",
        "barSizeSetting": "1 min",
    }
    ids = set()
    bars = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        headers = reader.fieldnames or []
        required = {*expected, "date", "conId", *_VALUES}
        if set(headers) != required or len(headers) != len(required):
            raise ValueError("expected IBKR contract, TRADES request and minute fields")
        for row in reader:
            if None in row or None in row.values() or any(row[k] != v for k, v in expected.items()):
                raise ValueError("incomplete or mismatched IBKR contract or request")
            if not re.fullmatch(r"[1-9][0-9]*", row["conId"]):
                raise ValueError("invalid IBKR conId")
            ids.add(row["conId"])
            if not re.fullmatch(r"[0-9]{1,10}", row["date"]):
                raise ValueError("expected IBKR epoch-second minute start")
            start = datetime.fromtimestamp(int(row["date"]), UTC)
            if not all(re.fullmatch(r"[0-9]{1,10}(\.[0-9]+)?", row[k]) for k in _OHLC):
                raise ValueError("expected decimal IBKR index points")
            if not re.fullmatch(r"[0-9]{1,16}", row["volume"]) or int(row["volume"]) > 2**53:
                raise ValueError("expected exactly representable integer contract volume")
            bars.append(
                MinuteBar(
                    session,
                    contract,
                    start,
                    start + _MINUTE,
                    "ibkr",
                    start,
                    Decimal(row["open"]),
                    Decimal(row["high"]),
                    Decimal(row["low"]),
                    Decimal(row["close"]),
                    int(row["volume"]),
                )
            )
    if len(ids) != 1:
        raise ValueError("expected one IBKR conId per fixture")
    return ids.pop(), bars


def import_fixture(
    root: Path,
    path: Path,
    source: str,
    session: MarketSession,
    contract: MESContract,
    as_of: datetime,
    partitions: PartitionDates,
) -> PriceFixture:
    """Pin one outright/session in its partition store, including the exact source bytes."""
    partition = partitions.partition(session.trade_date)
    if as_of.utcoffset() is None:
        raise ValueError("source availability requires an explicit timezone")
    with TemporaryDirectory() as tmp:
        copied = Path(tmp) / "minute.csv"
        shutil.copyfile(path, copied)
        if source == "databento":
            instrument_id, bars = _databento(copied, session, contract, as_of)
            venue = "GLBX.MDP3"
        elif source == "ibkr":
            instrument_id, bars = _ibkr(copied, session, contract)
            venue = "CME"
        else:
            raise ValueError("unsupported fixture source")
        bars.sort(key=lambda b: b.start)
        if len({b.start for b in bars}) != len(bars):
            raise ValueError("duplicate minute in dated outright")
        if bars[-1].end > as_of:
            raise ValueError("source availability precedes completed minute")

        metadata = {
            "evidence": "synthetic_fixture",
            "normalization": "mes-minute-fixture/v1",
            "partition": partition,
            "partition_dates": "/".join(d.isoformat() for d in astuple(partitions)),
            "trade_date": session.trade_date.isoformat(),
            "opens_at": session.opens_at.isoformat(),
            "closes_at": session.closes_at.isoformat(),
            "selected_contract": session.contract.symbol,
            "selected_expiry": session.contract.expiry.isoformat(),
            "selected_roll_date": session.contract.roll_date.isoformat(),
            "expiry": contract.expiry.isoformat(),
            "roll_date": contract.roll_date.isoformat(),
            "instrument_id": instrument_id,
        }
        store = DataStore(root / partition)
        start = bars[0].start.date().isoformat()
        end = (bars[-1].start.date() + timedelta(days=1)).isoformat()
        stamp = as_of.astimezone(UTC).isoformat()
        raw = store.ingest_file(
            dataset=Dataset.MES_HISTORY_INPUT,
            provider=source,
            source=venue,
            symbols=[contract.symbol],
            start=start,
            end=end,
            as_of=stamp,
            file_path=copied,
            source_metadata=metadata,
        )
        store.verify_snapshot(raw)
    frame = pd.DataFrame(
        [
            {
                "ts": b.start,
                "symbol": contract.symbol,
                "open": float(b.open),
                "high": float(b.high),
                "low": float(b.low),
                "close": float(b.close),
                "adj_close": float(b.close),
                "volume": b.volume,
            }
            for b in bars
        ]
    )
    snapshot = store.ingest_bars(
        provider=source,
        source=venue,
        symbols=[contract.symbol],
        start=start,
        end=end,
        as_of=stamp,
        frame=frame,
        timeframe="1m",
        adjustment="none",
        source_metadata={
            **metadata,
            "input_snapshot_id": raw.snapshot_id,
            "input_sha256": raw.content_hash,
        },
    )
    store.verify_snapshot(snapshot)
    return PriceFixture(snapshot, tuple(bars), store.data_dir.resolve())


def compare_fixtures(databento: PriceFixture, ibkr: PriceFixture) -> dict[str, Any]:
    """Compare all OHLCV fields on shared minutes and report each feed's unmatched minutes."""
    left, right = databento.bars[0], ibkr.bars[0]
    if (left.source, right.source) != ("databento", "ibkr"):
        raise ValueError("expected Databento and IBKR fixtures respectively")
    if left.session != right.session or left.contract != right.contract:
        raise ValueError("comparison requires the same exchange session and dated outright")
    db = {b.start: b for b in databento.bars}
    ib = {b.start: b for b in ibkr.bars}
    common = sorted(db.keys() & ib.keys())
    differences = []
    for minute in common:
        fields = {
            k: {"databento": str(getattr(db[minute], k)), "ibkr": str(getattr(ib[minute], k))}
            for k in _VALUES
            if getattr(db[minute], k) != getattr(ib[minute], k)
        }
        if fields:
            differences.append({"start": minute.isoformat(), "fields": fields})
    if not common:
        comparison = "no_shared_minutes"
    elif differences or db.keys() != ib.keys():
        comparison = "differences"
    else:
        comparison = "fixture_agreement"
    return {
        "comparison": comparison,
        "real_overlap": "pending",
        "evidence": "synthetic_fixture",
        "trade_date": left.session.trade_date.isoformat(),
        "contract": left.contract.symbol,
        "databento_snapshot": databento.snapshot.snapshot_id,
        "ibkr_snapshot": ibkr.snapshot.snapshot_id,
        "matched_minutes": len(common),
        "differences": differences,
        "databento_only": [t.isoformat() for t in sorted(db.keys() - ib.keys())],
        "ibkr_only": [t.isoformat() for t in sorted(ib.keys() - db.keys())],
    }
