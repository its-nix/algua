"""Owned Databento minute bars: one reader for every futures market.

``read`` returns every contract's 1-minute bars for one data root, with the actual contract in
``instrument_id`` (``v.0`` files show the volume-front contract; MES files are one per contract).

Guards (AGENTS.md rules 1-3):

- It cannot read the sealed years. ``through`` may not be later than ``SEALED``; files that start
  on or after ``through`` are never opened, and rows at or after 00:00 Chicago time on ``through``
  are dropped before anything is cached or returned. The blind judge, running as its own
  operating-system user, is the one exception.
- It cannot change silently. Each file is identified by its SHA-256, and the returned
  ``fingerprint`` hashes the list of files read. Studies record it next to their results.

Every file is hashed on every read. Files are parsed once per content hash and cutoff and cached
as parquet under ``cache``, so a changed file can never be served from a stale cache.
"""

import hashlib
import os
import pwd
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from algua.markets.specs import CT, SEALED, folders, pattern

COLUMNS = ["instrument_id", "open", "high", "low", "close", "volume"]
JUDGE_USER = "algua-judge"
_PARSER = "1"  # bump when _parse changes; COLUMNS is part of the cache key too


@dataclass(frozen=True, eq=False)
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
    try:
        return date.fromisoformat(path.stem.split("_")[-2])
    except (IndexError, ValueError):
        raise ValueError(f"{path.name}: expected <prefix>_<start>_<end>.csv") from None


def source_files(raw: Path, data: str, through: date) -> list[Path]:
    """The files of the first folder that holds ``data`` exports, those starting before ``through``.

    No matching export in any folder is an error, so a misnamed folder can never read as "no data".
    A file's name gives its start as a UTC date; a file starting on ``through`` itself is skipped,
    which can drop a few pre-cutoff hours (data lost, never leaked).
    """
    for folder in folders(data):
        found = sorted((raw / folder).glob(pattern(data)), key=lambda p: (file_start(p), p.name))
        if found:
            return [p for p in found if file_start(p) < through]
    tried = ", ".join(f"{f}/{pattern(data)}" for f in folders(data))
    raise FileNotFoundError(f"no {data} exports under {raw} (tried {tried})")


def _sha(path: Path) -> str:
    """The file's SHA-256, computed on every read: the fingerprint never trusts file metadata."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _parse(path: Path, end: pd.Timestamp) -> pd.DataFrame:
    bars = pd.read_csv(path, usecols=["ts_event", *COLUMNS])
    ts = pd.to_datetime(bars.pop("ts_event"), utc=True)
    bars.insert(0, "ts", ts)
    return bars[bars["ts"] < end].reset_index(drop=True)


def _cache_tag() -> str:
    return hashlib.sha256(f"{_PARSER} {','.join(COLUMNS)}".encode()).hexdigest()[:12]


def _cached(path: Path) -> pd.DataFrame | None:
    """A cached parse, or None when absent or unreadable (it is then rebuilt from the file)."""
    if not path.exists():
        return None
    try:
        frame = pd.read_parquet(path)
    except Exception:  # noqa: BLE001 - a damaged cache is rebuilt, never trusted
        return None
    return frame if list(frame.columns) == ["ts", *COLUMNS] else None


def _write(path: Path, frame: pd.DataFrame) -> None:
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    frame.to_parquet(tmp, index=False)
    tmp.replace(path)


def _os_user() -> str:
    """The account this process runs as, from the kernel: environment variables cannot fake it."""
    try:
        return pwd.getpwuid(os.geteuid()).pw_name
    except KeyError:  # an account without a name, as in some containers
        return ""


def check_seal(through: date, judge: bool) -> None:
    """Refuse a read past the sealed start, except by the judge as its own system user (rule 3)."""
    if through > SEALED and not (judge and _os_user() == JUDGE_USER):
        raise ValueError(f"research reads stop at the sealed start {SEALED}")


def read(raw: Path, data: str, through: date = SEALED, cache: Path | None = None,
         judge: bool = False) -> Minutes:
    """Every bar of ``data`` before 00:00 CT on ``through`` (at most the sealed start)."""
    check_seal(through, judge)
    end = cutoff(through)
    frames, files = [], []
    for path in source_files(raw, data, through):
        sha = _sha(path)
        files.append((path.name, sha))
        cached = cache / f"{sha[:24]}-{through}-{_cache_tag()}.parquet" if cache else None
        frame = _cached(cached) if cached else None
        if frame is None:
            frame = _parse(path, end)
            if cached:
                cached.parent.mkdir(parents=True, exist_ok=True)
                _write(cached, frame)
        frames.append(frame[frame["ts"] < end])
    if not frames:
        raise ValueError(f"no {data} file starts before {through}")
    frame = pd.concat(frames, ignore_index=True)
    frame = frame.sort_values(["ts", "instrument_id"], kind="stable").reset_index(drop=True)
    return Minutes(data, frame, tuple(files), through)
