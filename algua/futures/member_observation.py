"""Closed-minute observation by the two installed, trusted synthetic fixture workers."""

import asyncio
import json
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from algua.futures import offline_desk, synthetic_worker
from algua.futures.desk_replay import Frame
from algua.futures.market import MES_TICK_SIZE, MinuteBar


@dataclass(frozen=True)
class MemberReply:
    member: str
    request: bytes
    stdout: bytes | None
    available_at: datetime
    complete: bool


@dataclass(frozen=True)
class Batch:
    bar: MinuteBar
    members: tuple[MemberReply, ...]
    available_at: datetime

    def wires(self) -> dict[str, bytes]:
        # A missing reply stays missing. The executor validates completeness and priority.
        return {m.member: m.stdout for m in self.members if m.complete and m.stdout is not None}

    def frame(self) -> Frame:
        return Frame(self.bar, tuple(self.wires().items()), available_at=self.available_at)


def _run(request: bytes) -> bytes:
    return subprocess.run(
        [sys.executable, "-ISB", str(Path(synthetic_worker.__file__).resolve()), "--stdin"],
        input=request,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={},
        timeout=10,
        check=True,
    ).stdout


def worker_request(member: str, cap: int, bar: MinuteBar) -> bytes:
    ctx = offline_desk.context(member, cap, bar)
    return json.dumps(
        dict(
            member=member,
            contract=ctx.contract,
            episode=ctx.episode,
            close_ticks=int(bar.close / MES_TICK_SIZE),
        )
    ).encode()


async def capture(
    bar: MinuteBar,
    clock: Callable[[], datetime],
    *,
    members: offline_desk.MemberRoster = offline_desk.MEMBERS,
) -> Batch:
    """Receive one batch on a trusted synthetic clock, without reading execution state."""

    def now() -> datetime:
        stamp = clock()
        if stamp.utcoffset() is None or stamp < bar.end:
            raise ValueError("expected an aware clock at or after the decision close")
        return stamp.astimezone(UTC)

    if (
        bar.source != offline_desk.BAR_SOURCE
        or bar.contract != bar.session.contract
        or bar.source_timestamp != bar.end
    ):
        raise ValueError("expected a trusted synthetic selected-contract close")
    now()

    async def collect(member: str, cap: int) -> MemberReply:
        request = worker_request(member, cap, bar)
        try:
            stdout = await asyncio.to_thread(_run, request)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            return MemberReply(member, request, exc.stdout, now(), False)
        except (OSError, subprocess.SubprocessError):
            return MemberReply(member, request, None, now(), False)
        return MemberReply(member, request, stdout, now(), True)

    replies = await asyncio.gather(*(collect(*member) for member in members))
    return Batch(bar, tuple(replies), now())
