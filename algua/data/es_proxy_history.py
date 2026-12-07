"""Import Databento ES continuous (``ES.v.0``) OHLCV-1m exports as pre-MES research history.

MES first traded on 2019-05-06. Before that the full-size ES contract trades the same index at the
same prices and tick (0.25 points), so its minutes stand in for MES in research only: never as
execution prices and never for fills on a dated MES contract. Each front-contract run of the
continuous export (one Databento ``instrument_id``) becomes one bars snapshot labelled with the
quarterly MES-style symbol it stands in for (``MESH2015``), normalization
``es-proxy-ohlcv-1m/v1``, with the CME roll rule used for MES (eight days before the third-Friday
expiry) recorded in its metadata. The session loader uses these snapshots only before 2019-05-06.
"""

from __future__ import annotations

import csv
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from statistics import median

import pandas as pd

from algua.data.files import logical_bars_hash
from algua.data.models import Dataset, SnapshotRecord
from algua.data.store import DataStore

ES_PROXY_NORMALIZATION = "es-proxy-ohlcv-1m/v1"
MES_FIRST_SESSION = date(2019, 5, 6)
_PRICES = ["open", "high", "low", "close"]
_FIELDS = ["ts_event", "rtype", "publisher_id", "instrument_id", *_PRICES, "volume", "symbol"]
_CODES = {3: "H", 6: "M", 9: "U", 12: "Z"}
_PATTERN = "ES.v.0_ohlcv-1m_*.csv"


def third_friday(year: int, month: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(4 - first.weekday()) % 7 + 14)


def quarterly_contracts(first: date, last: date) -> list[tuple[str, date, date]]:
    """(MES-style symbol, expiry, roll date) for every quarterly contract live in [first, last]."""
    out = []
    for year in range(first.year, last.year + 2):
        for month, code in _CODES.items():
            expiry = third_friday(year, month)
            roll = expiry - timedelta(days=8)
            if roll > first and expiry - timedelta(days=100) <= last:
                out.append((f"MES{code}{year:04}", expiry, roll))
    return out


def _read(path: Path) -> pd.DataFrame:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        header = next(rows, [])
        if sorted(header) != sorted(_FIELDS):
            raise ValueError(f"{path.name}: expected CSV headers {_FIELDS}")
        frame = pd.DataFrame(rows, columns=header)
    if frame.empty or frame.isna().any().any():
        raise ValueError(f"{path.name}: empty or incomplete export")
    if not (frame["rtype"].eq("33").all() and frame["publisher_id"].eq("1").all()):
        raise ValueError(f"{path.name}: expected GLBX.MDP3 OHLCV-1m records")
    if not frame["symbol"].eq("ES.v.0").all():
        raise ValueError(f"{path.name}: expected the ES.v.0 continuous series")
    for column in _PRICES:
        if not frame[column].str.fullmatch(r"[0-9]{1,10}\.(?:0+|250*|50*|750*)").all():
            raise ValueError(f"{path.name}: expected decimal prices in quarter-point ticks")
    return frame


def import_es_proxy(store: DataStore, raw_dir: Path, as_of: str) -> list[SnapshotRecord]:
    stamp = datetime.fromisoformat(as_of)
    if stamp.tzinfo is None:
        raise ValueError("as-of must include a timezone")
    stamp_utc = stamp.astimezone(UTC).isoformat()
    files = sorted(raw_dir.expanduser().glob(_PATTERN))
    if not files:
        raise ValueError(f"no {_PATTERN} files in {raw_dir}")
    inputs, frames = [], []
    for path in files:
        frames.append(_read(path))
        raw = store.ingest_file(
            dataset=Dataset.MES_HISTORY_INPUT, provider="databento", source="GLBX.MDP3",
            symbols=["ES.v.0"], start=path.stem.split("_")[-2], end=path.stem.split("_")[-1],
            as_of=stamp_utc, file_path=path,
        )
        store.verify_snapshot(raw)
        inputs.append(raw.snapshot_id)
    export = pd.concat(frames, ignore_index=True)
    ts = pd.to_datetime(export["ts_event"], format="ISO8601", utc=True, errors="raise")
    if ts.duplicated().any() or not ts.eq(ts.dt.floor("min")).all():
        raise ValueError("expected unique minute-start timestamps")
    if ts.max() + pd.Timedelta(minutes=1) > stamp:
        raise ValueError("as-of precedes the end of an input bar")
    if ts.max().date() >= MES_FIRST_SESSION:
        raise ValueError("ES proxy history must end before MES first traded")
    prices = export[_PRICES].astype("float64")
    if (prices["low"] > prices[["open", "close"]].min(axis=1)).any() or (
        prices["high"] < prices[["open", "close"]].max(axis=1)
    ).any():
        raise ValueError("open and close must be inside the reported low/high range")
    frame = prices.assign(ts=ts, volume=export["volume"].astype("int64"),
                          adj_close=prices["close"], instrument_id=export["instrument_id"])
    frame = frame.sort_values("ts")
    contracts = quarterly_contracts(ts.min().date(), ts.max().date())
    out, used = [], set()
    for iid, rows in frame.groupby("instrument_id", sort=False):
        middle = median(d.toordinal() for d in rows["ts"].dt.date.unique())
        symbol, expiry, roll = next(c for c in contracts if middle < c[2].toordinal())
        if symbol in used:
            raise ValueError(f"two ES instruments map to {symbol}")
        used.add(symbol)
        bars = rows.drop(columns="instrument_id").assign(symbol=symbol)
        start = bars["ts"].min().date().isoformat()
        end = (bars["ts"].max() + pd.Timedelta(days=1)).date().isoformat()
        record = store.ingest_bars(
            provider="databento", source="GLBX.MDP3", symbols=[symbol], start=start, end=end,
            as_of=stamp_utc, frame=bars, timeframe="1m", adjustment="none",
            source_metadata={
                "normalization": ES_PROXY_NORMALIZATION,
                "proxy_of": "ES.v.0",
                "instrument_id": str(iid),
                "contract_month": expiry.isoformat()[:7],
                "expiry": expiry.isoformat(),
                "roll_date": roll.isoformat(),
                "input_snapshot_ids": ",".join(inputs),
            },
        )
        store.verify_snapshot(record)
        persisted = store.read_bars(record.snapshot_id).rename_axis("ts").reset_index()
        if logical_bars_hash(persisted) != record.content_hash:
            raise ValueError(f"snapshot {record.snapshot_id}: bars content hash mismatch")
        out.append(record)
    return out
