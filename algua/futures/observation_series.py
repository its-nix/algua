"""Replay only the dated synthetic fixture windows explicitly listed in a manifest."""

import hashlib
from dataclasses import asdict
from datetime import date
from itertools import pairwise
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from algua.contracts.canonical import canonical_json
from algua.futures import desk_replay, observation_record, offline_desk
from algua.futures.observation_accounting import session_accounting


class ScheduledCapture(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    trade_date: date
    capture: str = Field(min_length=1)


def replay_series(manifest: Path, *, members: offline_desk.MemberRoster | None = None) -> dict:
    members = offline_desk.MEMBERS if members is None else members
    schedule = TypeAdapter(list[ScheduledCapture]).validate_json(manifest.read_bytes(), strict=True)
    if not schedule or any(a.trade_date >= b.trade_date for a, b in pairwise(schedule)):
        raise ValueError("declare one capture per trade date in strictly increasing order")

    policy = observation_record.scoring_policy()
    records = []
    for item in schedule:
        try:
            record = observation_record.load_scored(
                manifest.parent / item.capture, policy, members=members
            )
        except FileNotFoundError as exc:
            raise FileNotFoundError(
                f"missing capture for {item.trade_date}: {item.capture}"
            ) from exc
        except ValueError as exc:
            raise ValueError(f"{item.trade_date}: {exc}") from exc
        if record.batches[0].bar.session.trade_date != item.trade_date:
            raise ValueError(f"capture trade date differs from declared {item.trade_date}")
        records.append(record)

    frames = tuple(b.frame() for record in records for b in record.batches)
    replay = desk_replay.replay(frames, members=members, stop_at_unresolved=True)
    last = replay.attempts[-1]
    unresolved = last if last.unresolved_proposals else None
    certain = iter(replay.attempts)
    sessions = []
    for record in records:
        batches = record.batches
        attempts = []
        for batch in batches:
            bar = batch.bar
            if unresolved is None or bar.end < unresolved.close:
                attempt = next(certain)
            else:
                # Price and cutoff gates precede every account-dependent decision.
                outcome = "unknown"
                if not bar.volume:
                    outcome = "invalid_bar"
                elif not bar.session.allows_entry(bar.end):
                    outcome = "entry_cutoff"
                attempt = desk_replay.Attempt(bar.end, None, (), outcome)
            attempts.append(attempt)
        desk_complete = unresolved is None or batches[-1].bar.end < unresolved.close
        ledger = session_accounting(
            batches, tuple(attempts), members=members, desk_complete=desk_complete
        )
        sessions.append(
            {
                **ledger,
                "observation_complete": ledger["complete"],
                "desk_complete": desk_complete,
                "signals_observed": True
                if ledger["modeled_member_episodes"]
                else (False if ledger["complete"] else None),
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
    desk_complete = unresolved is None
    scoring_policy = policy.model_dump(mode="json")
    report_inputs = {
        "format": "synthetic-observation-series-v1",
        "capture_sha256": [record.digest for record in records],
        "scoring_policy": scoring_policy,
    }
    return {
        "first_unresolved_decision": (
            {"close": unresolved.close.isoformat(), "reason": unresolved.outcome}
            if unresolved
            else None
        ),
        "fills_complete": desk_complete,
        "desk_complete": desk_complete,
        "mode": "synthetic_offline",
        "coverage": "declared_nine_minute_fixture_windows",
        "evidence_admitted": False,
        "broker_sends": 0,
        "replay_input_sha256": replay.input_sha256,
        "report_input_sha256": hashlib.sha256(canonical_json(report_inputs).encode()).hexdigest(),
        "scoring_policy": scoring_policy,
        "sessions": sessions,
        "fills": [asdict(fill) for fill in replay.fills],
        "observation_complete": complete,
        "complete": complete and desk_complete,
        "scheduled_desk_overhead_cents": sum(s["scheduled_desk_overhead_cents"] for s in sessions),
        "executable_desk_net_cents": (
            sum(s["executable_desk_net_cents"] for s in sessions) if desk_complete else None
        ),
    }
