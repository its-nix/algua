"""Synthetic-only B5 exercise. Each invocation starts with private, empty fixture state."""

import asyncio
import json
from contextlib import ExitStack
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from algua.futures import offline_desk, signed_fixture, synthetic_worker
from algua.futures.journal import Fee, Fill, Leg, Order, Snapshot, paper_journal
from algua.futures.market import MES_TICK_SIZE, MarketSession, MinuteBar, fixture_schedule
from algua.futures.offline_desk import (
    ACCOUNT,
    BAR_SOURCE,
    EntryBlocked,
    Observation,
    context,
    contract_id,
    decide,
    observe,
)
from algua.futures.offline_packages import offline_package_session
from algua.futures.simulator import simulate
from algua.futures.workers import Role, WorkerBlocked, worker_output

_MINUTE = timedelta(minutes=1)


def fixture_bar(session: MarketSession, start: datetime, low: int = 24000) -> MinuteBar:
    price = 24000 * MES_TICK_SIZE
    return MinuteBar(
        session,
        session.contract,
        start,
        start + _MINUTE,
        BAR_SOURCE,
        start + _MINUTE,
        price,
        price,
        low * MES_TICK_SIZE,
        price,
        1,
    )


async def fixture_replies(bar: MinuteBar, folder: Path, image: str | None) -> dict[str, bytes]:
    """The default is a trusted wire fixture. Only the installed fixture program can be mounted."""

    async def reply(member: str, cap: int) -> bytes:
        request = context(member, cap, bar)
        ticks = int(bar.close / MES_TICK_SIZE)
        if image is None:
            return json.dumps(
                synthetic_worker.fixture_reply(
                    member,
                    request.episode,
                    request.contract,
                    ticks,
                )
            ).encode()
        path = folder / member
        path.write_text(
            json.dumps(
                dict(
                    member=member,
                    episode=request.episode,
                    contract=request.contract,
                    close_ticks=ticks,
                )
            )
        )
        return await worker_output(
            image, Role.STRATEGY, Path(synthetic_worker.__file__), path, timeout=10
        )

    # Await every cleanup even when one worker fails. Never admit a partial batch.
    results = await asyncio.gather(
        *(reply(*item) for item in offline_desk.MEMBERS), return_exceptions=True
    )
    replies = {}
    for (member, _), result in zip(offline_desk.MEMBERS, results, strict=True):
        if isinstance(result, WorkerBlocked):
            raise EntryBlocked("worker_blocked", f"{member}: {result}") from result
        if isinstance(result, BaseException):
            raise result
        replies[member] = result
    return replies


Scenario = Literal["timed_exit", "gap_stop", "daily_limit"]


def smoke(
    day: date,
    image: str | None = None,
    scenario: Scenario = "timed_exit",
    *,
    signed_fixture_dir: Path | None = None,
) -> dict:
    schedule = fixture_schedule()
    session = schedule.on(day)
    decision = fixture_bar(session, session.entry_cutoff - 2 * _MINUTE)
    now = int(decision.end.timestamp())
    empty = Snapshot(ACCOUNT, True, {}, (), (), ())
    with TemporaryDirectory(prefix="algua-b5-") as directory:
        folder = Path(directory)
        with ExitStack() as stack:
            policy = None
            if signed_fixture_dir is None:
                journal = stack.enter_context(paper_journal(folder / "synthetic.sqlite", ACCOUNT))
            else:
                if image is not None or scenario != "timed_exit":
                    raise ValueError("signed fixture supports only the trusted timed_exit fixture")
                journal, verifier = stack.enter_context(
                    offline_package_session(
                        signed_fixture_dir / "synthetic.sqlite",
                        ACCOUNT,
                        signed_fixture_dir / "allowed_signers",
                    )
                )
                policy = signed_fixture.authorize(
                    journal, verifier, signed_fixture_dir, decision, schedule, empty, scenario
                )
            sent: list[Leg] = []
            opening = Observation(empty, now, 24000)
            selected = asyncio.run(
                decide(
                    journal,
                    decision,
                    lambda: fixture_replies(decision, folder, image),
                    lambda: (now, opening),
                    send_close=sent.append,
                    policy=policy,
                )
            )
            member, proposal, legs = selected.member, selected.proposal, selected.legs
            if member is None or proposal is None:
                raise ValueError("expected a fixture entry")
            working = tuple(Order(leg, "working", "synthetic/" + leg.ref) for leg in legs)
            ack = replace(empty, orders=working)
            observe(journal, session, Observation(ack, now, 24000), now, send_close=sent.append)

            # Generate broker reports from H3 only AFTER journal intent. The first
            # trade-through is on the next minute. The resting timed child exits unaided.
            cursor = decision.end
            following = []
            if scenario == "gap_stop":
                first = fixture_bar(session, cursor, low=23999)
                price = 23970 * MES_TICK_SIZE
                following = [
                    first,
                    replace(
                        fixture_bar(session, first.end),
                        open=price,
                        high=price,
                        low=price,
                        close=price,
                    ),
                ]
                exit_role = "S"
            else:
                while cursor <= session.timed_exit:
                    following.append(fixture_bar(session, cursor, low=23999))
                    cursor += _MINUTE
                exit_role = "T"
            episode = simulate(member, proposal, decision, following)
            if (
                not episode.entry
                or not episode.exit
                or episode.outcome != {"T": "force_flat", "S": "stop"}[exit_role]
            ):
                raise ValueError("unexpected synthetic broker fixture outcome")
            entry = Fill("synthetic-entry", legs[0].ref, episode.entry.ticks, 1)
            held = Snapshot(
                ACCOUNT,
                True,
                {contract_id(session): legs[0].side},
                (replace(working[0], status="filled"), *working[1:]),
                (entry,),
                (Fee(entry.execution, 60),),
            )
            if scenario == "daily_limit":
                # Inject an adverse quote while the entry is filled and all exits still rest.
                stamp = int(following[0].end.timestamp())
                observe(
                    journal, session, Observation(held, stamp, 23670), stamp, send_close=sent.append
                )
                raise ValueError("daily limit fixture did not block the desk")
            for bar in following[:-1]:
                stamp = int(bar.end.timestamp())
                observe(
                    journal, session, Observation(held, stamp, 24000), stamp, send_close=sent.append
                )
            exit_leg = next(leg for leg in legs if leg.role == exit_role)
            exit_fill = Fill("synthetic-exit", exit_leg.ref, episode.exit.ticks, 2)
            terminal = Snapshot(
                ACCOUNT,
                True,
                {},
                tuple(
                    replace(
                        order,
                        status="filled" if order.leg.role in ("P", exit_role) else "cancelled",
                    )
                    for order in working
                ),
                (entry, exit_fill),
                (*held.fees, Fee(exit_fill.execution, 60)),
            )
            for stamp in (
                int(episode.terminal_at.timestamp()),
                int(session.flat_check.timestamp()),
            ):
                observe(
                    journal,
                    session,
                    Observation(terminal, stamp, 24000),
                    stamp,
                    send_close=sent.append,
                )
            return {
                **({"package_sha256": policy.digest} if policy else {}),
                "mode": "synthetic_offline",
                "account": ACCOUNT,
                "broker_connection": "pending",
                "broker_qualification": "pending",
                "broker_sends": 0,
                "evidence_admitted": False,
                "proposal_source": "isolated_fixture_worker" if image else "trusted_wire_fixture",
                "session": day.isoformat(),
                "contract": session.contract.symbol,
                "member": member,
                "skipped_priority": [m for m, _ in offline_desk.MEMBERS if m != member],
                "episode": proposal.episode,
                "decision_bar_start": decision.start.isoformat(),
                "decision_close": decision.end.isoformat(),
                "entry_minute": episode.entry.minute.isoformat(),
                "exit_minute": episode.exit.minute.isoformat(),
                "outcome": episode.outcome,
                "staged_roles": [leg.role for leg in legs],
                "quiescent": journal.last_recovery.quiescent if journal.last_recovery else False,
                "net_cents": journal.marked_pnl({}),
            }
