import asyncio
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from algua.futures.proposal import EntryContext, validate
from algua.futures.workers import Role, WorkerBlocked, collect, submit_research, worker_output

CTX = EntryContext("MESZ6", "member-7/bar-10", 2000)
ROW = dict(
    version=1,
    episode=CTX.episode,
    contract=CTX.contract,
    side="long",
    entry_ticks=24000,
    stop_ticks=23984,
    target_ticks=24020,
)


@pytest.mark.parametrize(
    "changes",
    [
        {"episode": "old"},
        {"contract": "MESH7"},
        {"side": "buy"},
        {"stop_ticks": 24001},
        {"target_ticks": 23999},
        {"stop_ticks": 23983},
        {"entry_ticks": 24000.5},
        {"entry_ticks": True},
        {"entry_ticks": float("nan")},
        {"version": True},
        {"size": 2},
    ],
)
def test_bad_proposals(changes):
    with pytest.raises(ValueError):
        validate(json.dumps(ROW | changes).encode(), CTX)


def test_missing_risk_cap_fails_closed():
    with pytest.raises(ValueError):
        EntryContext("MESZ6", CTX.episode, float("nan"))


def test_wire():
    assert validate(json.dumps(ROW).encode(), CTX).side == "long"
    short = ROW | dict(side="short", stop_ticks=24016, target_ticks=23980)
    assert validate(json.dumps(short).encode(), CTX).side == "short"
    flat = {k: v for k, v in ROW.items() if not k.endswith("_ticks")} | {"side": "flat"}
    assert validate(json.dumps(flat).encode(), CTX).entry_ticks is None
    for bad in [b"[]", json.dumps(ROW).replace('"version":', '"version": 2, "version":').encode()]:
        with pytest.raises(ValueError):
            validate(bad, CTX)


@pytest.fixture
def image():
    if not (value := os.environ.get("ALGUA_B3_TEST_IMAGE")):
        pytest.skip("set ALGUA_B3_TEST_IMAGE to a local Python image ID for Linux probes")
    return value


def stage(root: Path, name: str, data: str) -> Path:
    path = root / name
    path.write_text(data)
    path.chmod(0o444)
    return path


@pytest.mark.parametrize("role", list(Role))
def test_actual_worker_view(tmp_path, image, role):
    inputs = {r: stage(tmp_path, r.name, r.name) for r in Role}
    forbidden = [
        stage(tmp_path, name, "synthetic private marker")
        for name in ("trading.db", "result", "backup", "credentials")
    ]
    invisible = [str(p) for p in [*inputs.values(), *forbidden, tmp_path / "mail.sqlite"]]
    program = stage(
        tmp_path,
        "probe.py",
        f"""
import errno, os, socket, sys
from pathlib import Path
assert os.getuid() == os.getgid() == {role.value}
for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX):
    try:
        socket.socket(family)
    except PermissionError as exc:
        assert exc.errno == errno.EPERM
    else:
        raise AssertionError(family)
assert sys.stdin.buffer.read(1) == b''
assert 'NoNewPrivs:\t1' in Path('/proc/self/status').read_text()
assert not set(os.environ) - {{'PATH', 'LC_CTYPE'}}
assert Path('/input').read_text() == {role.name!r}
assert not any(Path(p).exists() for p in {invisible!r})
assert not Path('/var/run/docker.sock').exists()
for path in ['/input', '/worker.py', '/usr/local/lib/b3-test', '/trading.db']:
    try:
        open(path, 'ab').close()
    except OSError:
        continue
    raise AssertionError(path)
print('synthetic submission')
""",
    )
    out = asyncio.run(worker_output(image, role, program, inputs[role], timeout=10))
    assert out == b"synthetic submission\n"
    if role == Role.RESEARCH:
        db = tmp_path / "mail.sqlite"
        for _ in range(2):
            asyncio.run(submit_research(image, program, inputs[role], db, timeout=10))
        with closing(sqlite3.connect(db)) as conn:
            assert conn.execute("SELECT payload FROM submissions").fetchall() == [(out,)]


def test_collector_deadline_and_exits(tmp_path, image):
    feed = stage(tmp_path, "closed-bar", "{}")

    async def exercise(program, timeout, reason):
        events = []

        async def timed_exit():
            await asyncio.sleep(0.05)
            events.append("timed exit")

        async def entry():
            with pytest.raises(WorkerBlocked, match=reason):
                await collect(image, program, feed, CTX, timeout=timeout)
            events.append("entry blocked")

        await asyncio.gather(entry(), timed_exit())
        assert events == ["timed exit", "entry blocked"]

    for i, (code, timeout, reason) in enumerate(
        [
            ("import time; time.sleep(60)", 1, "timed out"),
            ("print('invalid')", 10, "invalid proposal"),
            ("print('x'*1000000)", 10, "exceeded limit"),
            (
                "print(" + repr(json.dumps(ROW)) + "); raise SystemExit(1)",
                10,
                "worker command failed",
            ),
        ]
    ):
        asyncio.run(exercise(stage(tmp_path, f"worker{i}.py", code), timeout, reason))
    valid = stage(tmp_path, "valid.py", "print(" + repr(json.dumps(ROW)) + ")")
    assert asyncio.run(collect(image, valid, feed, CTX, timeout=10)).side == "long"
