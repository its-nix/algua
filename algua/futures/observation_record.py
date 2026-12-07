"""Immutable, session-sized input records for the trusted synthetic observer."""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from algua.contracts.canonical import canonical_json
from algua.futures import account, observation_accounting, offline_desk, simulator
from algua.futures.market import MES_TICK_SIZE, MarketSession, MinuteBar, fixture_schedule
from algua.futures.member_observation import Batch, MemberReply, worker_request
from algua.primitives.atomic_io import fsync_dir, write_bytes_durable
from algua.primitives.flock import file_lock

_BAR = TypeAdapter(MinuteBar)
_MINUTE = timedelta(minutes=1)


class ScoringPolicy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    simulator_version: str = Field(min_length=1)
    tick_value_usd: Decimal = Field(gt=0)
    fee_per_fill_usd: Decimal = Field(ge=0)
    stop_adverse_ticks_from_worse_of_stop_or_open: int = Field(ge=0)
    timed_exit_adverse_ticks_from_open: int = Field(ge=0)
    overhead_policy: str = Field(min_length=1)
    scheduled_overhead_cents: int = Field(ge=0)


def scoring_policy() -> ScoringPolicy:
    return ScoringPolicy(
        simulator_version=simulator.VERSION,
        tick_value_usd=simulator._TICK_VALUE,
        fee_per_fill_usd=simulator._FEE,
        stop_adverse_ticks_from_worse_of_stop_or_open=simulator.STOP_SLIPPAGE_TICKS,
        timed_exit_adverse_ticks_from_open=simulator.TIMED_EXIT_SLIPPAGE_TICKS,
        overhead_policy=observation_accounting.SCHEDULED_OVERHEAD_POLICY,
        scheduled_overhead_cents=observation_accounting.SCHEDULED_OVERHEAD_CENTS,
    )


@dataclass(frozen=True)
class Capture:
    digest: str
    batches: tuple[Batch, ...]
    original_policy: ScoringPolicy | None
    encoded: bytes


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


def _record(
    batches: tuple[Batch, ...],
    policy: ScoringPolicy | None,
    *,
    members: offline_desk.MemberRoster | None,
) -> Capture:
    members = offline_desk.MEMBERS if members is None else members
    offline_desk.validate_members(members)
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
        for reply, (member, cap) in zip(batch.members, members, strict=True):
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
        "format": "synthetic-observe-v1" if policy is None else "synthetic-observe-v2",
        **({"scoring_policy": policy.model_dump(mode="json")} if policy is not None else {}),
        "account": offline_desk.ACCOUNT,
        "members": members,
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
    encoded = canonical_json({"sha256": digest, "inputs": payload}).encode()
    return Capture(digest, batches, policy, encoded)


def save(
    path: Path,
    batches: tuple[Batch, ...],
    policy: ScoringPolicy,
    *,
    members: offline_desk.MemberRoster | None = None,
) -> str:
    record = _record(batches, policy, members=members)
    publish(path, record)
    return record.digest


def publish(path: Path, record: Capture) -> None:
    if not path.parent.is_dir():
        raise ValueError("capture parent directory must exist")
    with file_lock(path.with_name(path.name + ".lock")):
        if path.exists():
            if path.read_bytes() != record.encoded:
                raise ValueError("conflicting or damaged observation capture")
            fsync_dir(path.parent)
        else:
            write_bytes_durable(record.encoded, path)


def load(path: Path, *, members: offline_desk.MemberRoster | None = None) -> Capture:
    encoded = path.read_bytes()
    try:
        inputs = json.loads(encoded)["inputs"]
        policy = None
        if inputs["format"] == "synthetic-observe-v2":
            policy = ScoringPolicy.model_validate_json(canonical_json(inputs["scoring_policy"]))
        elif inputs["format"] != "synthetic-observe-v1":
            raise ValueError("unsupported observation format")
        rows = inputs["batches"]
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
        record = _record(batches, policy, members=members)
        # Verify the checksum, current configuration, completeness and exact schema together.
        if record.encoded != encoded:
            raise ValueError("capture identity mismatch")
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("damaged or incompatible synthetic observation capture") from exc
    return record


class PolicyMismatch(ValueError):
    """Original scoring economics cannot be verified under the current policy."""


def load_scored(
    path: Path,
    policy: ScoringPolicy,
    *,
    members: offline_desk.MemberRoster | None = None,
    diagnostic_rescore: bool = False,
) -> Capture:
    record = load(path, members=members)
    if record.original_policy != policy and not diagnostic_rescore:
        reason = (
            "original scoring policy is unverified in this legacy capture"
            if record.original_policy is None
            else "captured scoring policy differs from current policy"
        )
        raise PolicyMismatch(reason)
    return record
