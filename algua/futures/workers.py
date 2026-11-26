"""Trusted B3 dispatcher. Workers receive two staged files and one bounded output pipe."""

import asyncio
import hashlib
import math
import re
import sqlite3
import uuid
from enum import IntEnum
from pathlib import Path
from subprocess import DEVNULL, PIPE

from algua.futures.proposal import MAX_WIRE, EntryContext, Proposal, validate


class Role(IntEnum):
    RESEARCH = 31001
    HOLDOUT = 31002
    STRATEGY = 31003


class WorkerBlocked(RuntimeError):
    """The caller must block entries for this decision."""


def _mount(source: Path, target: str) -> str:
    # Only the trusted dispatcher may prepare or change the staging directory.
    path = source.resolve(strict=True)
    if source.is_symlink() or not path.is_file() or any(c in str(path) for c in ',"\n\r'):
        raise ValueError("invalid worker mount")
    return f"type=bind,src={path},dst={target},readonly"


async def _docker(*args: str, limit: int) -> bytes:
    proc = await asyncio.create_subprocess_exec(
        "docker",
        *args,
        stdin=DEVNULL,
        stdout=PIPE,
        stderr=DEVNULL,
        limit=8192,
    )
    assert proc.stdout is not None
    output = bytearray()
    try:
        while chunk := await proc.stdout.read(8192):
            if len(output) + len(chunk) > limit:
                raise WorkerBlocked("worker output exceeded limit")
            output.extend(chunk)
        if await proc.wait():
            raise WorkerBlocked("worker command failed")
        return bytes(output)
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.communicate()


async def worker_output(
    image: str, role: Role, program: Path, input_file: Path, *, timeout: float
) -> bytes:
    """Trusted parameters only. Dispatch asynchronously from the entry task."""
    if not isinstance(role, Role):
        raise WorkerBlocked("unknown worker role")
    if not re.fullmatch("sha256:[0-9a-f]{64}", image):
        raise WorkerBlocked("worker requires a pinned local image")
    if not math.isfinite(timeout) or timeout <= 0:
        raise WorkerBlocked("worker requires a positive finite deadline")
    name = f"algua-b3-{uuid.uuid4().hex}"
    limit = MAX_WIRE if role is Role.STRATEGY else 1024 * 1024
    try:
        async with asyncio.timeout(timeout):
            await _docker(
                "create",
                "--pull=never",
                "--name",
                name,
                "--network=none",
                "--ipc=none",
                "--read-only",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--pids-limit=32",
                "--memory=128m",
                "--memory-swap=128m",
                "--cpus=0.5",
                "--ulimit",
                "core=0:0",
                "--log-driver=none",
                "--no-healthcheck",
                "--user",
                f"{role.value}:{role.value}",
                "--hostname",
                "worker",
                "--mount",
                _mount(Path(__file__).with_name("worker_guard.py"), "/guard.py"),
                "--mount",
                _mount(program, "/worker.py"),
                "--mount",
                _mount(input_file, "/input"),
                "--entrypoint",
                "/usr/bin/env",
                image,
                "-i",
                "PATH=/usr/local/bin:/usr/bin:/bin",
                "/usr/local/bin/python",
                "-ISB",
                "/guard.py",
                limit=256,
            )
            return await _docker("start", "--attach", name, limit=limit)
    except (TimeoutError, OSError, ValueError) as exc:
        raise WorkerBlocked("worker unavailable or timed out") from exc
    finally:
        # Kill the container, including descendants, even if the attached client disappeared.
        try:
            async with asyncio.timeout(5):
                await _docker("rm", "--force", name, limit=256)
        except (OSError, TimeoutError, WorkerBlocked) as exc:
            raise WorkerBlocked(f"verify worker cleanup: {name}") from exc


async def collect(
    image: str, program: Path, closed_bar: Path, context: EntryContext, *, timeout: float
) -> Proposal:
    payload = await worker_output(image, Role.STRATEGY, program, closed_bar, timeout=timeout)
    try:
        return validate(payload, context)
    except (ValueError, RecursionError) as exc:
        raise WorkerBlocked("invalid proposal") from exc


def submit(mailbox: Path, payload: bytes) -> None:
    """Trusted receiver stores one complete research output. It sends no receipt to research."""
    if not 0 < len(payload) <= 1024 * 1024:
        raise ValueError("invalid submission size")
    db = sqlite3.connect(mailbox)
    try:
        with db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS submissions "
                "(digest TEXT PRIMARY KEY, payload BLOB NOT NULL)"
            )
            db.execute(
                "INSERT INTO submissions VALUES (?, ?) ON CONFLICT(digest) DO NOTHING",
                (hashlib.sha256(payload).hexdigest(), payload),
            )
    finally:
        db.close()


async def submit_research(
    image: str, program: Path, research_input: Path, mailbox: Path, *, timeout: float
) -> None:
    payload = await worker_output(image, Role.RESEARCH, program, research_input, timeout=timeout)
    await asyncio.to_thread(submit, mailbox, payload)
