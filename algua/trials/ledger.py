"""The single trial ledger: every attempt from every research system, counted once (rule 4).

The record is ``ledger.csv`` in the repository, so every machine and every review sees the same
count. Rows are added, never edited or removed. Each row is one of two kinds:

- ``snapshot``: a machine ledger's own count, read on ``date``. The latest snapshot of a source
  counts. The futures idea ledger and the funnel's ledger live on the VPS. The lab kept two
  ledgers (Mac and VPS) that diverged, so its count is the union of variant ids in
  ``lab_variants.txt``.
- ``study``: one hand-run test written up in ``docs/research``, with its number of settings. A new
  study adds its row in the same change as its write-up. Reproducing a recorded result adds none.

``count`` also takes what the machine ledgers hold now. A live count above the snapshot means the
file is stale: the higher number counts, and the source is listed in ``stale`` until the file
catches up (futures: a new snapshot row; lab: the ``lab_unrecorded`` ids added to
``lab_variants.txt`` and a new lab row with the new length). A snapshot lower than the one before
it is refused, so the count can only rise. A live count below the snapshot is listed in
``behind``: it is another or a reset copy (the counts may overlap, so they are not added), and
its trials may be missing until someone reconciles it. Reads files only; no data, no network.
"""

import csv
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

LEDGER = Path(__file__).with_name("ledger.csv")
LAB_VARIANTS = Path(__file__).with_name("lab_variants.txt")
KINDS = ("snapshot", "study")
LAB, FUTURES, FUNNEL, STUDIES = "lab", "futures_ideas", "funnel", "studies"
SOURCES = {"snapshot": (LAB, FUTURES, FUNNEL), "study": (STUDIES,)}
FIELDS = ["date", "kind", "source", "id", "trials", "evidence"]


@dataclass(frozen=True)
class Row:
    day: date
    kind: str
    source: str
    id: str
    trials: int
    evidence: str


def rows(path: Path = LEDGER) -> list[Row]:
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            raise ValueError(f"{path.name}: columns must be {FIELDS}")
        out = []
        for raw in reader:
            line = reader.line_num
            if None in raw or None in raw.values():
                raise ValueError(f"{path.name} line {line}: needs exactly {len(FIELDS)} columns "
                                 "(quote evidence that contains a comma)")
            try:
                out.append(Row(date.fromisoformat(raw["date"]), raw["kind"], raw["source"],
                               raw["id"], int(raw["trials"]), raw["evidence"]))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{path.name} line {line}: {exc}") from exc
    seen: set[tuple[str, str]] = set()
    for r in out:
        if r.kind not in KINDS:
            raise ValueError(f"{r.id}: kind must be one of {KINDS}")
        if r.source not in SOURCES[r.kind]:
            raise ValueError(f"{r.id}: a {r.kind} row's source must be one of {SOURCES[r.kind]}")
        if r.trials < 1 or not r.evidence.strip():
            raise ValueError(f"{r.id}: a row needs at least one trial and its evidence")
        if r.kind == "study" and (r.source, r.id) in seen:
            raise ValueError(f"{r.id}: a study is counted once")
        seen.add((r.source, r.id))
    return out


def lab_variants(path: Path = LAB_VARIANTS) -> frozenset[str]:
    return frozenset(line.strip() for line in path.read_text().splitlines() if line.strip())


def count(live: Mapping[str, int] | None = None, live_lab: Iterable[str] = (),
          path: Path = LEDGER, lab_path: Path = LAB_VARIANTS) -> dict[str, Any]:
    """Total trials, per source, and which sources hold more now than the file records."""
    snapshots: dict[str, Row] = {}
    studies = 0
    for r in rows(path):
        if r.kind == "study":
            studies += r.trials
            continue
        last = snapshots.get(r.source)
        if last is not None and (r.day < last.day or r.trials < last.trials):
            raise ValueError(f"{r.id}: a {r.source} snapshot must be later and no lower than the "
                             f"one before it ({last.trials} on {last.day})")
        snapshots[r.source] = r
    by_source = {s: r.trials for s, r in snapshots.items() if s != LAB}
    stale, behind = [], []
    for source, n in (live or {}).items():
        if n > by_source.get(source, 0):
            by_source[source] = n
            stale.append(source)
        elif n < by_source.get(source, 0):
            behind.append(source)  # another or a reset copy: its trials may be uncounted
    known = lab_variants(lab_path)
    if LAB in snapshots and snapshots[LAB].trials != len(known):
        raise ValueError(f"the lab snapshot says {snapshots[LAB].trials} trials but "
                         f"{lab_path.name} lists {len(known)}")
    lab = known | frozenset(live_lab)
    unrecorded = sorted(lab - known)
    if unrecorded:
        stale.append(LAB)
    by_source[LAB] = len(lab)
    by_source[STUDIES] = studies
    return {"total": sum(by_source.values()), "by_source": by_source, "stale": sorted(stale),
            "behind": sorted(behind), "lab_unrecorded": unrecorded}
