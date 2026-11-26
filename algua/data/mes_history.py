"""Offline, single-contract Databento OHLCV-1m export ingestion."""

from __future__ import annotations

import csv
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from algua.data.files import logical_bars_hash
from algua.data.models import Dataset, SnapshotRecord
from algua.data.store import DataStore

_MONTH_CODES = {"03": "H", "06": "M", "09": "U", "12": "Z"}
_PRICES = ["open", "high", "low", "close"]
_FIELDS = ["ts_event", "rtype", "publisher_id", "instrument_id", "symbol", *_PRICES, "volume"]


def _read_csv(path: Path) -> pd.DataFrame:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        header = next(rows, [])
        if len(set(header)) != len(header) or not set(_FIELDS).issubset(header):
            raise ValueError(f"expected unique CSV headers including {_FIELDS}")
        frame = pd.DataFrame(rows, columns=header)
    if frame.empty or frame.isna().any().any():
        raise ValueError("empty or incomplete MES history")
    if not frame["rtype"].eq("33").all():
        raise ValueError("expected Databento OHLCV-1m record type 33")
    if not frame["publisher_id"].eq("1").all():
        raise ValueError("expected GLBX.MDP3 publisher 1")
    if (
        frame["instrument_id"].nunique() != 1
        or not frame["instrument_id"].str.fullmatch(r"[1-9][0-9]*").all()
    ):
        raise ValueError("expected one Databento instrument_id per contract")
    return frame


def dated_symbols(month: str) -> tuple[str, str, str]:
    """Accepted Databento aliases, with the stored four-digit symbol last."""
    if not re.fullmatch(r"[0-9]{4}-(03|06|09|12)", month):
        raise ValueError("contract month must be a quarterly YYYY-MM")
    year = month[:4]
    prefix = "MES" + _MONTH_CODES[month[5:]]
    return prefix + year[-1:], prefix + year[-2:], prefix + year


def _normalize(frame: pd.DataFrame, month: str, as_of: datetime) -> pd.DataFrame:
    symbols = dated_symbols(month)
    if not frame["symbol"].isin(symbols).all():
        raise ValueError("expected dated MES symbols matching the declared contract month")

    labels = frame["ts_event"]
    if not labels.str.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}:[0-9]{2}"
        r"(?:\.[0-9]{1,9})?(?:Z|[+-][0-9]{2}:[0-9]{2})"
    ).all():
        raise ValueError("ts_event must be an ISO timestamp with an explicit timezone")
    ts = pd.to_datetime(labels, format="ISO8601", utc=True, errors="raise")
    if not ts.eq(ts.dt.floor("min")).all() or ts.duplicated().any():
        raise ValueError("expected unique minute-start timestamps")
    if ts.max() + pd.Timedelta(minutes=1) > as_of:
        raise ValueError("as-of precedes the end of an input bar")
    # One-digit vendor year codes repeat every decade. Reject the wrong decade even
    # when the operator-supplied month and the raw symbol share the same suffix.
    delivery = pd.Timestamp(month + "-01", tz="UTC")
    if ts.min() < delivery - pd.DateOffset(years=9) or ts.max() >= delivery + pd.DateOffset(
        months=1
    ):
        raise ValueError("bar dates are inconsistent with the declared contract month")

    # Pretty-price CSV uses decimal points. Requiring them prevents accidentally
    # accepting the vendor's integer nanounit encoding as outright contract prices.
    for column in _PRICES:
        if not frame[column].str.fullmatch(r"[0-9]{1,10}\.(?:0+|250*|50*|750*)").all():
            raise ValueError("expected decimal MES prices in quarter-point ticks")
    prices = frame[_PRICES].astype("float64")
    if (prices <= 0).any().any():
        raise ValueError("MES prices must be positive")
    if (prices["low"] > prices[["open", "close"]].min(axis=1)).any() or (
        prices["high"] < prices[["open", "close"]].max(axis=1)
    ).any():
        raise ValueError("open and close must be inside the reported low/high range")
    if not frame["volume"].str.fullmatch(r"[0-9]{1,16}").all():
        raise ValueError("volume must be an unsigned integer contract count")
    volume = frame["volume"].astype("int64")
    if (volume > 2**53).any():
        raise ValueError("volume exceeds the exact integer range of the frozen bar schema")
    return prices.assign(ts=ts, symbol=symbols[-1], volume=volume, adj_close=prices["close"])


def import_mes_history(
    store: DataStore, path: Path, contract_month: str, as_of: str
) -> SnapshotRecord:
    stamp = datetime.fromisoformat(as_of)
    if stamp.tzinfo is None:
        raise ValueError("as-of must include a timezone")
    with TemporaryDirectory() as tmp:
        # Parse and archive the same private copy even if the operator replaces the export.
        source = Path(tmp) / "ohlcv-1m.csv"
        shutil.copyfile(path.expanduser(), source)
        export = _read_csv(source)
        frame = _normalize(export, contract_month, stamp)
        start = frame["ts"].min().date().isoformat()
        end = (frame["ts"].max() + pd.Timedelta(days=1)).date().isoformat()
        symbols = [frame["symbol"].iat[0]]
        stamp_utc = stamp.astimezone(UTC).isoformat()
        raw = store.ingest_file(
            dataset=Dataset.MES_HISTORY_INPUT,
            provider="databento",
            source="GLBX.MDP3",
            symbols=symbols,
            start=start,
            end=end,
            as_of=stamp_utc,
            file_path=source,
        )
    store.verify_snapshot(raw)
    bars = store.ingest_bars(
        provider="databento",
        source="GLBX.MDP3",
        symbols=symbols,
        start=start,
        end=end,
        as_of=stamp_utc,
        frame=frame,
        timeframe="1m",
        adjustment="none",
        source_metadata={
            "normalization": "mes-ohlcv-1m/v1",
            "contract_month": contract_month,
            "input_snapshot_id": raw.snapshot_id,
            "input_sha256": raw.content_hash,
            "instrument_id": export["instrument_id"].iat[0],
        },
    )
    store.verify_snapshot(bars)
    persisted = store.read_bars(bars.snapshot_id).rename_axis("ts").reset_index()
    if logical_bars_hash(persisted) != bars.content_hash:
        raise ValueError(f"snapshot {bars.snapshot_id}: normalized bars content hash mismatch")
    return bars
