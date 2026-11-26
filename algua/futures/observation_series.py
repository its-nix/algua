"""Replay only the dated synthetic fixture windows explicitly listed in a manifest."""

from dataclasses import asdict
from datetime import date
from itertools import pairwise
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from algua.futures import desk_replay, observation_record
from algua.futures.observation_accounting import session_accounting


class ScheduledCapture(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    trade_date: date
    capture: str = Field(min_length=1)


def replay_series(manifest: Path) -> dict:
    schedule = TypeAdapter(list[ScheduledCapture]).validate_json(manifest.read_bytes(), strict=True)
    if not schedule or any(a.trade_date >= b.trade_date for a, b in pairwise(schedule)):
        raise ValueError("declare one capture per trade date in strictly increasing order")

    policy = observation_record.scoring_policy()
    records = []
    for item in schedule:
        try:
            record = observation_record.load_scored(manifest.parent / item.capture, policy)
        except FileNotFoundError as exc:
            raise FileNotFoundError(
                f"missing capture for {item.trade_date}: {item.capture}"
            ) from exc
        except ValueError as exc:
            raise ValueError(f"{item.trade_date}: {exc}") from exc
        if record.batches[0].bar.session.trade_date != item.trade_date:
            raise ValueError(f"capture trade date differs from declared {item.trade_date}")
        records.append(record)

    replay = desk_replay.replay(tuple(b.frame() for record in records for b in record.batches))
    sessions = []
    start = 0
    for record in records:
        batches = record.batches
        attempts = replay.attempts[start : start + len(batches)]
        start += len(batches)
        ledger = session_accounting(batches, attempts)
        sessions.append(
            {
                **ledger,
                "signals_observed": bool(ledger["modeled_member_episodes"])
                if ledger["complete"]
                else None,
                "capture_sha256": record.digest,
                "window_start": batches[0].bar.start.isoformat(),
                "window_end": batches[-1].bar.end.isoformat(),
                "observed_minutes": len(batches),
                "attempts": [
                    {
                        "close": a.close.isoformat(),
                        "outcome": a.outcome,
                        "staged_episode": a.episode.proposal.episode if a.episode else None,
                        "member": a.member,
                    }
                    for a in attempts
                ],
            }
        )
    complete = all(s["complete"] for s in sessions)
    return {
        "mode": "synthetic_offline",
        "coverage": "declared_nine_minute_fixture_windows",
        "evidence_admitted": False,
        "broker_sends": 0,
        "replay_input_sha256": replay.input_sha256,
        "scoring_policy": policy.model_dump(mode="json"),
        "sessions": sessions,
        "fills": [asdict(fill) for fill in replay.fills],
        "complete": complete,
        "scheduled_desk_overhead_cents": sum(s["scheduled_desk_overhead_cents"] for s in sessions),
        "executable_desk_net_cents": (
            sum(s["executable_desk_net_cents"] for s in sessions) if complete else None
        ),
    }
