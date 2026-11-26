"""H2 exchange-date partitions and their immutable dataset-root binding."""

from dataclasses import astuple, dataclass
from datetime import date
from pathlib import Path

from algua.data.store import DataStore
from algua.primitives.atomic_io import fsync_dir, write_bytes_durable
from algua.primitives.flock import file_lock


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

    def bind(self, root: Path) -> str:
        """Adopt consistent legacy manifests or verify the existing root plan before ingest."""
        dates = "/".join(day.isoformat() for day in astuple(self))
        encoded = (dates + "\n").encode("ascii")
        plan = root / "partition-dates"
        with file_lock(root / "partition-dates.lock"):
            if plan.exists():
                if plan.read_bytes() != encoded:
                    raise ValueError("conflicting MES partition plan")
                # A previous writer could have died between rename and directory fsync.
                fsync_dir(root)
            else:
                self._check_legacy_partitions(root, dates)
                write_bytes_durable(encoded, plan)
        return dates

    def _check_legacy_partitions(self, root: Path, dates: str) -> None:
        for label in ("train", "validation", "sealed"):
            for record in DataStore(root / label).list_snapshots():
                meta = record.metadata.source_metadata or {}
                if (
                    meta.get("partition_dates") != dates
                    or meta.get("partition") != label
                    or self.partition(date.fromisoformat(meta.get("trade_date", ""))) != label
                ):
                    raise ValueError("existing snapshot conflicts with MES partition plan")
