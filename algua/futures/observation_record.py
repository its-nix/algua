"""Immutable, session-sized input records for the trusted synthetic observer."""

import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

from pydantic import TypeAdapter

from algua.contracts.canonical import canonical_json
from algua.futures import account, offline_desk
from algua.futures.market import MES_TICK_SIZE, MarketSession, MinuteBar, fixture_schedule
from algua.futures.member_observation import Batch, MemberReply, worker_request
from algua.primitives.atomic_io import fsync_dir, write_bytes_durable
from algua.primitives.flock import file_lock

_BAR = TypeAdapter(MinuteBar)
_MINUTE = timedelta(minutes=1)


def first_start(session: MarketSession) -> datetime:
    return session.entry_cutoff - 4 * _MINUTE


def member_fields(reply: MemberReply) -> dict:
    return {
        "member": reply.member,
        "request_hex": reply.request.hex(),
        "stdout_hex": reply.stdout.hex() if reply.stdout is not None else None,
        "available_at": reply.available_at.isoformat(),
        "complete": reply.complete,
    }


def _record(batches: tuple[Batch, ...]) -> tuple[str, bytes]:
    if not batches:
        raise ValueError("empty observation capture")
    session = fixture_schedule().on(batches[0].bar.session.trade_date)
    start = first_start(session)
    rows = []
    for batch in batches:
        bar = batch.bar
        if (
            bar.session != session
            or bar.contract != session.contract
            or bar.start != start
            or bar.source != offline_desk.BAR_SOURCE
            or bar.source_timestamp != bar.end
        ):
            raise ValueError("invalid synthetic observation bar or coverage")
        start = bar.end
        for reply, (member, cap) in zip(batch.members, offline_desk.MEMBERS, strict=True):
            if (
                reply.member != member
                or reply.request != worker_request(member, cap, bar)
                or type(reply.complete) is not bool
                or (reply.complete and reply.stdout is None)
                or not bar.end <= reply.available_at <= batch.available_at
            ):
                raise ValueError("invalid synthetic member observation")
        rows.append(
            {
                "bar": _BAR.dump_python(bar, mode="json"),
                "members": [member_fields(reply) for reply in batch.members],
                "complete": all(reply.complete for reply in batch.members),
                "available_at": batch.available_at.isoformat(),
            }
        )
    if start != session.entry_expiry:
        raise ValueError("incomplete synthetic observation interval")
    payload = {
        "format": "synthetic-observe-v1",
        "account": offline_desk.ACCOUNT,
        "members": offline_desk.MEMBERS,
        "opening_equity_cents": offline_desk.OPENING_EQUITY,
        "margin_cents": offline_desk.FIXTURE_MARGIN,
        "max_mark_age_seconds": offline_desk.MAX_MARK_AGE,
        "loss_limits_cents": {
            "daily": account.DAILY_LOSS,
            "peak": account.PEAK_LOSS,
            "pilot": account.PILOT_LOSS,
            "incubation": account.INCUBATION_LOSS,
        },
        "tick_size": str(MES_TICK_SIZE),
        "batches": rows,
    }
    digest = hashlib.sha256(canonical_json(payload).encode()).hexdigest()
    return digest, canonical_json({"sha256": digest, "inputs": payload}).encode()


def save(path: Path, batches: tuple[Batch, ...]) -> str:
    digest, encoded = _record(batches)
    if not path.parent.is_dir():
        raise ValueError("capture parent directory must exist")
    with file_lock(path.with_name(path.name + ".lock")):
        if path.exists():
            if path.read_bytes() != encoded:
                raise ValueError("conflicting or damaged observation capture")
            fsync_dir(path.parent)
        else:
            write_bytes_durable(encoded, path)
    return digest


def load(path: Path) -> tuple[str, tuple[Batch, ...]]:
    encoded = path.read_bytes()
    try:
        rows = json.loads(encoded)["inputs"]["batches"]
        batches = tuple(
            Batch(
                _BAR.validate_json(canonical_json(row["bar"]), strict=True),
                tuple(
                    MemberReply(
                        m["member"],
                        bytes.fromhex(m["request_hex"]),
                        None if m["stdout_hex"] is None else bytes.fromhex(m["stdout_hex"]),
                        datetime.fromisoformat(m["available_at"]),
                        m["complete"],
                    )
                    for m in row["members"]
                ),
                datetime.fromisoformat(row["available_at"]),
            )
            for row in rows
        )
        digest, expected = _record(batches)
        # Verify the checksum, current configuration, completeness and exact schema together.
        if expected != encoded:
            raise ValueError("capture identity mismatch")
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("damaged or incompatible synthetic observation capture") from exc
    return digest, batches
