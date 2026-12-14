"""Owned Databento minute bars: one reader for every futures market.

``read`` returns every contract's 1-minute bars for one data root, with the actual contract in
``instrument_id`` (``v.0`` files show the volume-front contract; MES files are one per contract).

Guards (AGENTS.md rules 1-3):

- It cannot read the sealed years. ``through`` may not be later than ``SEALED``; files that start
  on or after ``through`` are never opened, and rows at or after 00:00 Chicago time on ``through``
  are dropped before anything is cached or returned.
- It cannot change silently. Each file is identified by its SHA-256, and the returned
  ``fingerprint`` hashes the list of files read. Studies record it next to their results.

Files are parsed once per content hash and cutoff and cached as parquet under ``cache``.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from algua.markets.specs import CT, SEALED, folders, pattern

COLUMNS = ["instrument_id", "open", "high", "low", "close", "volume"]
_CACHE_VERSION = "1"


@dataclass(frozen=True)
class Minutes:
    data: str
    frame: pd.DataFrame  # ts (UTC), instrument_id, open, high, low, close, volume; by ts
    files: tuple[tuple[str, str], ...]  # (file name, sha256), in read order
    through: date

    @property
    def fingerprint(self) -> str:
        lines = "".join(f"{name} {sha}\n" for name, sha in self.files)
        return hashlib.sha256(f"{self.data} {self.through}\n{lines}".encode()).hexdigest()


def cutoff(through: date) -> pd.Timestamp:
    """00:00 Chicago time on ``through``, in UTC: the first instant a read may not see."""
    return pd.Timestamp(datetime.combine(through, time(0), ZoneInfo(CT))).tz_convert("UTC")


def file_start(path: Path) -> date:
    """``<prefix>_<start>_<end>.csv`` (Databento's export names)."""
    return date.fromisoformat(path.stem.split("_")[-2])


def source_files(raw: Path, data: str, through: date) -> list[Path]:
    for folder in folders(data):
        base = raw / folder
        if base.is_dir():
            found = sorted(base.glob(pattern(data)), key=lambda p: (file_start(p), p.name))
            return [p for p in found if file_start(p) < through]
    raise FileNotFoundError(f"no folder for {data} under {raw} (tried {', '.join(folders(data))})")


def _sha(path: Path, known: dict[str, list]) -> str:
    st = path.stat()
    key = str(path.resolve())
    hit = known.get(key)
    if hit and hit[0] == st.st_size and hit[1] == st.st_mtime_ns:
        return str(hit[2])
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    known[key] = [st.st_size, st.st_mtime_ns, digest.hexdigest()]
    return digest.hexdigest()


def _parse(path: Path, end: pd.Timestamp) -> pd.DataFrame:
    bars = pd.read_csv(path, usecols=["ts_event", *COLUMNS])
    ts = pd.to_datetime(bars.pop("ts_event"), utc=True)
    bars.insert(0, "ts", ts)
    return bars[bars["ts"] < end].reset_index(drop=True)


def _write(path: Path, frame: pd.DataFrame) -> None:
    tmp = path.with_suffix(".tmp")
    frame.to_parquet(tmp, index=False)
    tmp.replace(path)


def read(raw: Path, data: str, through: date = SEALED, cache: Path | None = None) -> Minutes:
    """Every bar of ``data`` before 00:00 CT on ``through`` (at most the sealed start)."""
    if through > SEALED:
        raise ValueError(f"research reads stop at the sealed start {SEALED}")
    end = cutoff(through)
    paths = source_files(raw, data, through)
    hashes_path = cache / "hashes.json" if cache else None
    known = json.loads(hashes_path.read_text()) if hashes_path and hashes_path.exists() else {}
    frames, files = [], []
    for path in paths:
        sha = _sha(path, known)
        files.append((path.name, sha))
        cached = cache / f"{sha[:24]}-{through}-v{_CACHE_VERSION}.parquet" if cache else None
        if cached and cached.exists():
            frame = pd.read_parquet(cached)
        else:
            frame = _parse(path, end)
            if cached:
                cached.parent.mkdir(parents=True, exist_ok=True)
                _write(cached, frame)
        frames.append(frame[frame["ts"] < end])
    if hashes_path:
        hashes_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = hashes_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(known, sort_keys=True))
        tmp.replace(hashes_path)
    frame = (pd.concat(frames, ignore_index=True) if frames
             else pd.DataFrame(columns=["ts", *COLUMNS]))
    frame = frame.sort_values(["ts", "instrument_id"], kind="stable").reset_index(drop=True)
    return Minutes(data, frame, tuple(files), through)
