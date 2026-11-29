import asyncio
import hashlib
import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, timedelta

import pytest
from typer.testing import CliRunner

from algua.cli.main import app
from algua.contracts.canonical import canonical_json
from algua.futures import offline_desk, offline_smoke, signed_fixture, synthetic_worker
from algua.futures.journal import Snapshot, paper_journal
from algua.futures.offline_packages import offline_package_session

DAY = date(2026, 3, 16)


def expected_inputs(bar, replies):
    rows = [
        {
            "member": member,
            "cap_cents": cap,
            "episode": f"{member}/{bar.end.isoformat()}",
            "contract": bar.contract.symbol,
            "close_ticks": 24000,
            "reply_sha256": hashlib.sha256(replies[member]).hexdigest(),
        }
        for member, cap in (("primary", 2500), ("secondary", 2000))
    ]
    return hashlib.sha256(canonical_json(rows).encode()).hexdigest()


def setup_signer(folder, ceremony, monkeypatch, change=lambda: None):
    _, _, sign, anchor = ceremony
    (folder / "allowed_signers").write_bytes(anchor.read_bytes())
    issued = []

    def respond(directory, data, expiry):
        issued.append(data)
        sig = sign(data)
        change()
        return sig

    monkeypatch.setattr(signed_fixture, "request_signature", respond)
    return issued


def test_signed_synthetic_cli_links_exact_bytes_and_refuses_reopen(tmp_path, ceremony):
    _, _, sign, anchor = ceremony
    (tmp_path / "allowed_signers").write_bytes(anchor.read_bytes())
    package = tmp_path / "package.json"

    def external_signer():
        deadline = time.monotonic() + 10
        while not package.exists():
            if time.monotonic() >= deadline:
                raise TimeoutError("no package published")
            time.sleep(0.01)
        with (
            pytest.raises(BlockingIOError),
            paper_journal(tmp_path / "synthetic.sqlite", offline_desk.ACCOUNT),
        ):
            pytest.fail("signer acquired the execution lock")
        data = package.read_bytes()
        temp_sig = tmp_path / "signature.tmp"
        temp_sig.write_bytes(sign(data).read_bytes())
        temp_sig.rename(tmp_path / "package.json.sig")
        return data

    args = ["futures", "synthetic-smoke", "--signed-fixture-dir", str(tmp_path)]
    with ThreadPoolExecutor(max_workers=1) as pool:
        signer = pool.submit(external_signer)
        result = CliRunner().invoke(app, args)
        issued = signer.result()
    assert result.exit_code == 0, result.output
    body = json.loads(result.stdout)
    digest = hashlib.sha256(issued).hexdigest()
    desk = json.loads(issued)["desk"]
    assert desk["account"] == body["account"]
    assert [m["cap_cents"] for m in desk["members"]] == [2500, 2000]
    assert desk["members"][0]["row_sha256"] != desk["members"][1]["row_sha256"]
    assert desk["limits"]["incubation_floor_cents"] == 500_000
    assert body["package_sha256"] == digest
    unsigned = CliRunner().invoke(app, ["futures", "synthetic-smoke"])
    assert unsigned.exit_code == 0, unsigned.output
    assert {k: v for k, v in body.items() if k != "package_sha256"} == json.loads(unsigned.stdout)
    session = offline_smoke.fixture_schedule().on(DAY)
    bar = offline_smoke.fixture_bar(session, session.entry_cutoff - timedelta(minutes=2))
    replies = asyncio.run(offline_smoke.fixture_replies(bar, tmp_path, None))
    assert body["broker_sends"] == 0
    assert CliRunner().invoke(app, args).exit_code == 1
    with closing(sqlite3.connect(tmp_path / "synthetic.sqlite")) as db:
        assert db.execute(
            "SELECT package, bar, episode, finished, inputs_sha256 "
            "FROM b2_receipts JOIN b2_decisions USING(digest)"
        ).fetchall() == [
            (
                issued,
                int(offline_smoke.fixture_schedule().on(DAY).entry_cutoff.timestamp()) - 60,
                body["episode"],
                1,
                expected_inputs(bar, replies),
            )
        ]
        assert db.execute("SELECT DISTINCT episode FROM legs").fetchall() == [(body["episode"],)]
        assert db.execute("SELECT count(*) FROM legs").fetchone() == (4,)


@pytest.mark.parametrize("when", ["at_consume", "after_consume"])
@pytest.mark.parametrize(
    "field", ["worker", "priority", "cap", "account", "expiry", "margin", "daily_loss", "version"]
)
def test_changed_execution_is_refused(tmp_path, ceremony, monkeypatch, when, field):
    def change():
        if field == "worker":
            original = synthetic_worker.fixture_reply
            monkeypatch.setattr(synthetic_worker, "fixture_reply", lambda *args: original(*args))
        elif field == "priority":
            monkeypatch.setattr(offline_desk, "MEMBERS", offline_desk.MEMBERS[::-1])
        elif field == "cap":
            monkeypatch.setattr(offline_desk, "MEMBERS", (("primary", 2000), ("secondary", 2000)))
        elif field == "account":
            with closing(sqlite3.connect(tmp_path / "synthetic.sqlite")) as db, db:
                db.execute("UPDATE desk SET account='DEMO-B'")
        elif field == "margin":
            monkeypatch.setattr(offline_desk, "FIXTURE_MARGIN", 200_001)
        elif field == "daily_loss":
            monkeypatch.setattr(signed_fixture.account, "DAILY_LOSS", 40_001)
        elif field == "version":
            monkeypatch.setattr(signed_fixture.simulator, "VERSION", "different")
        else:
            monkeypatch.setattr(signed_fixture.time, "time", lambda: 10**12)
            monkeypatch.setattr("algua.futures.desk_signing.time.time", lambda: 10**12)

    setup_signer(tmp_path, ceremony, monkeypatch, change if when == "at_consume" else lambda: None)
    collect = offline_smoke.fixture_replies

    async def drift(*args):
        replies = await collect(*args)
        change()
        return replies

    if when == "after_consume":
        monkeypatch.setattr(offline_smoke, "fixture_replies", drift)
    reason = {"expiry": "expired", "account": "journal account"}.get(field, "differs")
    with pytest.raises(ValueError, match=reason):
        offline_smoke.smoke(DAY, signed_fixture_dir=tmp_path)
    with closing(sqlite3.connect(tmp_path / "synthetic.sqlite")) as db:
        assert db.execute("SELECT count(*) FROM legs").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM b2_receipts").fetchone() == (
            int(when == "after_consume"),
        )


@pytest.mark.parametrize("options", [{"scenario": "gap_stop"}, {"image": "unknown"}])
def test_unsupported_signed_mode_creates_no_intent(tmp_path, options):
    with pytest.raises(ValueError, match="supports only"):
        offline_smoke.smoke(DAY, signed_fixture_dir=tmp_path, **options)
    assert not (tmp_path / "synthetic.sqlite").exists()


@pytest.mark.parametrize(
    "interruption",
    [
        "BEFORE INSERT ON legs WHEN NEW.role='S'",
        "AFTER UPDATE OF finished ON b2_decisions",
    ],
)
def test_partial_leg_failure_rolls_back_episode_link(tmp_path, ceremony, monkeypatch, interruption):
    def interrupt_bracket():
        with closing(sqlite3.connect(tmp_path / "synthetic.sqlite")) as db:
            db.execute(
                f"CREATE TRIGGER interrupt {interruption} "
                "BEGIN SELECT RAISE(ABORT,'interrupted bracket'); END"
            )

    issued = setup_signer(tmp_path, ceremony, monkeypatch, interrupt_bracket)
    with pytest.raises(sqlite3.IntegrityError, match="interrupted bracket"):
        offline_smoke.smoke(DAY, signed_fixture_dir=tmp_path)
    with closing(sqlite3.connect(tmp_path / "synthetic.sqlite")) as db:
        assert db.execute(
            "SELECT digest, finished, episode, inputs_sha256 FROM b2_decisions"
        ).fetchall() == [(hashlib.sha256(issued[0]).hexdigest(), 0, None, None)]
        assert db.execute("SELECT count(*) FROM legs").fetchone() == (0,)
    with pytest.raises(FileExistsError):
        offline_smoke.smoke(DAY, signed_fixture_dir=tmp_path)


@pytest.mark.parametrize(
    ("member", "whitespace"), [("primary", False), ("secondary", False), ("primary", True)]
)
def test_reply_drift_rejected_before_stage(tmp_path, ceremony, monkeypatch, member, whitespace):
    setup_signer(tmp_path, ceremony, monkeypatch)
    collect = offline_smoke.fixture_replies

    async def drift(*args):
        replies = await collect(*args)
        wire = json.loads(replies[member])
        if member == "primary":
            assert wire["target_ticks"] == 24016
        if whitespace:
            replies[member] += b" "
        else:
            wire["target_ticks"] += 1
            replies[member] = json.dumps(wire).encode()
        return replies

    monkeypatch.setattr(offline_smoke, "fixture_replies", drift)
    with pytest.raises(ValueError, match="differs"):
        offline_smoke.smoke(DAY, signed_fixture_dir=tmp_path)
    with closing(sqlite3.connect(tmp_path / "synthetic.sqlite")) as db:
        assert db.execute("SELECT count(*) FROM legs").fetchone() == (0,)
        assert db.execute(
            "SELECT finished, episode, inputs_sha256 FROM b2_decisions"
        ).fetchone() == (0, None, None)


@pytest.mark.parametrize(
    "members", [(("secondary", 2000), ("primary", 2500)), (("primary", 2500), ("secondary", 2125))]
)
def test_signed_decision_rejects_a_different_execution_roster(
    tmp_path, ceremony, monkeypatch, members
):
    setup_signer(tmp_path, ceremony, monkeypatch)
    decide = offline_desk.decide

    async def substituted(*args, **kwargs):
        kwargs["members"] = members
        return await decide(*args, **kwargs)

    monkeypatch.setattr(offline_smoke, "decide", substituted)
    with pytest.raises(ValueError, match="differs from verified policy"):
        offline_smoke.smoke(DAY, signed_fixture_dir=tmp_path)
    with closing(sqlite3.connect(tmp_path / "synthetic.sqlite")) as db:
        assert db.execute("SELECT count(*) FROM legs").fetchone() == (0,)
        assert db.execute("SELECT finished FROM b2_decisions").fetchall() == [(0,)]


def test_post_stage_membership_drift_does_not_change_report(tmp_path, ceremony, monkeypatch):
    setup_signer(tmp_path, ceremony, monkeypatch)
    stage = offline_desk.stage_proposal

    def drift(*args, **kwargs):
        legs = stage(*args, **kwargs)
        monkeypatch.setattr(offline_desk, "MEMBERS", (("late", 2500),))
        return legs

    monkeypatch.setattr(offline_desk, "stage_proposal", drift)
    report = offline_smoke.smoke(DAY, signed_fixture_dir=tmp_path)
    assert report["skipped_priority"] == ["secondary"]


def test_measured_flat_worker_finishes_without_legs(tmp_path, ceremony, monkeypatch):
    def flat(member, episode, contract, close_ticks):
        return {"version": 1, "episode": episode, "contract": contract, "side": "flat"}

    monkeypatch.setattr(synthetic_worker, "fixture_reply", flat)
    setup_signer(tmp_path, ceremony, monkeypatch)
    schedule = offline_smoke.fixture_schedule()
    session = schedule.on(DAY)
    bar = offline_smoke.fixture_bar(session, session.entry_cutoff - timedelta(minutes=2))
    now = int(bar.end.timestamp())
    empty = Snapshot(offline_desk.ACCOUNT, True, {}, (), (), ())
    path = tmp_path / "synthetic.sqlite"
    with offline_package_session(path, offline_desk.ACCOUNT, tmp_path / "allowed_signers") as (
        journal,
        verifier,
    ):
        policy = signed_fixture.authorize(
            journal, verifier, tmp_path, bar, schedule, empty, "timed_exit"
        )
        decision = asyncio.run(
            offline_desk.decide(
                journal,
                bar,
                lambda: offline_smoke.fixture_replies(bar, tmp_path, None),
                lambda: (now, offline_desk.Observation(empty, now, 24000)),
                policy=policy,
            )
        )
        assert decision == offline_desk.Decision(None, None, (), ())
    replies = asyncio.run(offline_smoke.fixture_replies(bar, tmp_path, None))
    with closing(sqlite3.connect(path)) as db:
        assert db.execute(
            "SELECT finished, episode, inputs_sha256 FROM b2_decisions"
        ).fetchone() == (1, None, expected_inputs(bar, replies))
        assert db.execute("SELECT count(*) FROM legs").fetchone() == (0,)
