"""Offline intake of the two GLBX.MDP3 resolver responses for the frozen MES schedule."""

import csv
import hashlib
import io
import json
import os
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from itertools import pairwise
from pathlib import Path
from tempfile import NamedTemporaryFile

from algua.futures.history_quote import LEDGER_COVERAGE, QUOTE_FIELDS, _sessions
from algua.futures.history_resolver import (
    _END,
    _START,
    _Interval,
    _lookup,
    _mappings,
    _resolver,
    _unique_keys,
)
from algua.futures.market import _CHICAGO, MESContract, _minute

_REFERENCES = Path(__file__).with_name("history_references")
if not _REFERENCES.is_dir():  # Source checkout; wheels bundle the same three CSVs.
    _REFERENCES = Path(__file__).resolve().parents[2] / "docs/contracts"
_DAY = timedelta(days=1)


def _contracts() -> list[MESContract]:
    contracts = []
    for years in ("2019-2024", "2025-2026"):
        with (_REFERENCES / f"mes-rolls-{years}.csv").open() as stream:
            for row in csv.DictReader(stream):
                contracts.append(
                    MESContract(
                        row["symbol"],
                        date.fromisoformat(row["expiry"]),
                        date.fromisoformat(row["roll_date"]),
                    )
                )
    return contracts


def _check_sessions(
    payload: bytes,
    contracts: list[MESContract],
    mappings: dict[str, list[tuple[_Interval, str]]],
    quote_rows: list[dict[str, str]] | None = None,
) -> int:
    rows = csv.DictReader(io.StringIO(payload.decode("utf-8-sig")), strict=True)
    fields = rows.fieldnames or []
    required = {"trade_date", "opens_at", "closes_at"}
    if len(set(fields)) != len(fields) or not required.issubset(fields):
        raise ValueError("session ledger requires trade_date, opens_at and closes_at")
    sessions = []
    selected = set()
    for row in rows:
        if None in row or any(not row[k] for k in required):
            raise ValueError("incomplete session ledger row")
        day = date.fromisoformat(row["trade_date"])
        start, end = (_minute(datetime.fromisoformat(row[k])) for k in ("opens_at", "closes_at"))
        if not _START < day < _END or not timedelta(0) < end - start <= _DAY:
            raise ValueError("invalid session date or duration")
        if start.date() < _START or end.astimezone(_CHICAGO).date() > day:
            raise ValueError("invalid session interval for trade date")
        contract = next(c for c in contracts if day < c.roll_date)
        selected.add(contract.symbol)
        for field, expected in (
            ("symbol", contract.symbol),
            ("expiry", str(contract.expiry)),
            ("roll_date", str(contract.roll_date)),
        ):
            if field in row and row[field] != expected:
                raise ValueError(f"session {field} conflicts with frozen roll schedule")
        for field, expected_time in (("opens_utc", start), ("closes_utc", end)):
            if field in row and (
                not row[field] or _minute(datetime.fromisoformat(row[field])) != expected_time
            ):
                raise ValueError(f"inconsistent {field} in session ledger")
        left = start
        while left < end:
            span, _ = _lookup(mappings[contract.symbol], left.date(), contract.symbol)
            if "raw_symbol" in row and row["raw_symbol"] != span.value:
                raise ValueError("session raw_symbol conflicts with resolver mapping")
            right = min(end, datetime.combine(span.end, time.min, UTC))
            if quote_rows is not None:
                source = (
                    row.get("source")
                    or " ".join(
                        row.get(k) or ""
                        for k in ("source_id", "source_scope", "source_url", "source_locator")
                    ).strip()
                )
                if not source:
                    raise ValueError("quote intervals require a dated schedule source")
                quote_rows.append(
                    dict(
                        trade_date=str(day),
                        opens_at=left.isoformat(),
                        closes_at=right.isoformat(),
                        symbol=contract.symbol,
                        expiry=str(contract.expiry),
                        roll_date=str(contract.roll_date),
                        raw_symbol=span.value,
                        source=source,
                        coverage=LEDGER_COVERAGE,
                    )
                )
            left = right
        sessions.append((start, end, day))
    if not sessions:
        raise ValueError("empty session ledger")
    sessions.sort()
    for (_, end, day), (start, _, later_day) in pairwise(sessions):
        if end > start or day > later_day:
            raise ValueError("overlapping or misordered session ledger")
        if day != later_day and end.astimezone(_CHICAGO).date() != day:
            raise ValueError("missing final interval on exchange date")
    if sessions[-1][1].astimezone(_CHICAGO).date() != sessions[-1][2]:
        raise ValueError("missing final interval on exchange date")
    missing = sorted({c.symbol for c in contracts} - selected)
    if missing:
        raise ValueError(f"session ledger missing selected deliveries: {', '.join(missing)}")
    return len(sessions)


def intake_crosswalk(front: Path, raw: Path, sessions: Path, output: Path) -> dict[str, int | str]:
    """Write a private, non-overwriting crosswalk only after every input passes."""
    inputs = {
        k: p.read_bytes() for k, p in (("front", front), ("raw", raw), ("sessions", sessions))
    }
    contracts = _contracts()
    mappings = _mappings(contracts, _resolver(inputs["front"]), _resolver(inputs["raw"]))
    with (_REFERENCES / "mes-symbol-observations.csv").open() as stream:
        for obs in csv.DictReader(stream):
            symbol = obs["symbol"]
            span, key = _lookup(
                mappings[symbol], date.fromisoformat(obs["observed_utc_date"]), symbol
            )
            if (span.value, key) != (obs["raw_symbol"], obs["instrument_id"]):
                raise ValueError(f"mapping conflicts with published observation for {symbol}")
    count = _check_sessions(inputs["sessions"], contracts, mappings)
    segments = [
        dict(
            symbol=c.symbol,
            contract_month=c.contract_month,
            raw_symbol=span.value,
            instrument_id=key,
            d0=str(span.start),
            d1=str(span.end),
        )
        for c in contracts
        for span, key in mappings[c.symbol]
    ]
    counts = dict(
        deliveries=len(contracts), segments=len(segments), checked_session_intervals=count
    )
    artifact = dict(
        dataset="GLBX.MDP3",
        **counts,
        mappings=segments,
        sha256={k: hashlib.sha256(v).hexdigest() for k, v in inputs.items()},
    )
    with NamedTemporaryFile(dir=output.parent) as private:
        encoded = json.dumps(artifact, indent=2).encode()
        private.write(encoded)
        private.flush()
        os.link(private.name, output)
    return {**counts, "crosswalk_sha256": hashlib.sha256(encoded).hexdigest()}


def prepare_quote_manifest(
    crosswalk: Path, crosswalk_sha256: str, sessions: Path, output: Path
) -> dict[str, int | str]:
    """Join the intake-pinned mappings to exactly the ledger verified by intake."""
    encoded = crosswalk.read_bytes()
    if hashlib.sha256(encoded).hexdigest() != crosswalk_sha256:
        raise ValueError("crosswalk differs from verified SHA-256")
    artifact = json.loads(encoded, object_pairs_hook=_unique_keys)
    ledger = sessions.read_bytes()
    if hashlib.sha256(ledger).hexdigest() != artifact["sha256"]["sessions"]:
        raise ValueError("session ledger differs from crosswalk intake")
    mappings = defaultdict(list)
    for row in artifact["mappings"]:
        span = _Interval(
            date.fromisoformat(row["d0"]), date.fromisoformat(row["d1"]), row["raw_symbol"]
        )
        mappings[row["symbol"]].append((span, row["instrument_id"]))
    rows: list[dict[str, str]] = []
    count = _check_sessions(ledger, _contracts(), mappings, rows)
    with NamedTemporaryFile(dir=output.parent, mode="w", encoding="utf-8", newline="") as private:
        writer = csv.DictWriter(private, fieldnames=(*QUOTE_FIELDS, "source", "coverage"))
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda row: row["opens_at"]))
        private.flush()
        _sessions(Path(private.name))
        os.link(private.name, output)
    return dict(coverage=LEDGER_COVERAGE, session_intervals=count, quote_intervals=len(rows))


if __name__ == "__main__":
    import sys

    try:
        if len(sys.argv) != 5:
            raise ValueError("supply front.json raw.json sessions.csv output.json")
        print(json.dumps({"ok": True, **intake_crosswalk(*map(Path, sys.argv[1:]))}))
    except (OSError, ValueError, csv.Error) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        sys.exit(1)
