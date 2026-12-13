"""Disposable registries and trusted fixture workers; not autonomous research proof."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.usefixtures("stock_driver_identity")


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def cycle(tmp_path):
    from algua.operator.research_cycle import ResearchCycle
    from algua.registry.db import connect, migrate
    from algua.registry.ideas import IdeaRepository
    from tests.test_idea_attempts import _seed

    conn = connect(tmp_path / "fixture.db")
    migrate(conn)
    _seed(IdeaRepository(conn), n=3, category="momentum")
    yield ResearchCycle(conn, tmp_path / "cycles", "fixture-cycle")
    conn.close()


def _start(cycle, **kwargs):
    from algua.operator.research_cycle import CycleLimits
    return cycle.start(limits=kwargs.pop("limits", CycleLimits(max_hypotheses=2)),
                       context=kwargs.pop("context", {"snapshot": "fixture-pinned"}),
                       ttl_minutes=180, **kwargs)


def _report(tmp_path, rows):
    path = tmp_path / "report.md"
    path.write_text("```json\n" + json.dumps(
        {"hypotheses": [{"title": "Fixture", **r} for r in rows]}) + "\n```\n")
    return path


def test_data_blockage_finishes_execution_without_qualification_or_refutation(cycle, tmp_path):
    claimed, _ = _start(cycle)
    report = _report(tmp_path, [{'idea_id': i.id, 'outcome': 'data_blocked',
                                'reason': 'known non-PIT pilot'} for i in claimed])
    result = cycle.finish(phase='completed', worker_exit=0, report=report)
    assert result['ok'] is True
    assert result['blocked_count'] == 2 and result['error_count'] == 0
    assert result['ok_count'] == 0
    assert result['qualification_status'] == 'blocked'
    assert all(row['outcome'] == 'data_blocked' for row in cycle.rows())


def test_identity_context_is_detached_and_immutable(cycle):
    context = {"snapshot": "fixture-pinned", "nested": {"seed": 42}}
    claimed, running = _start(cycle, context=context)
    assert len(claimed) == 2 and running["unfinished_count"] == 2
    stored = cycle.path.read_bytes()
    context["nested"]["seed"] = 43
    with pytest.raises(ValueError, match="immutable"):
        _start(cycle, context=context)
    assert cycle.path.read_bytes() == stored
    assert len(cycle.rows()) == 2


def test_scratch_inventory_and_setup_context_must_match(cycle, tmp_path):
    from algua.operator.research_cycle import file_hash

    data = tmp_path / "scratch-data"
    data.mkdir()
    manifest = data / "manifest.jsonl"
    manifest.write_text('{"snapshot_id":"fixture-pinned"}\n')
    context = {"data_manifest_sha256": file_hash(manifest), "seed": 42}
    _start(cycle, context=context)
    cycle.verify_context(context=context, scratch_data=data)
    with pytest.raises(ValueError, match="context changed"):
        cycle.verify_context(context={**context, "seed": 43}, scratch_data=data)
    manifest.write_text('{"snapshot_id":"different"}\n')
    with pytest.raises(ValueError, match="manifest differs"):
        cycle.verify_context(context=context, scratch_data=data)
    result = cycle.finish(phase="setup_failed", worker_exit=1)
    assert result["error_count"] == 2 and result["unfinished_count"] == 0


def test_restart_recovers_commit_with_lost_stdout_and_never_reclaims(cycle):
    from algua.operator.research_cycle import ResearchCycle

    _start(cycle)  # simulate SIGKILL immediately after the claim COMMIT
    restarted = ResearchCycle(cycle.conn, cycle.directory, cycle.cycle_id)
    claimed, result = _start(restarted)
    assert claimed == []
    assert result["terminal_count"] == result["error_count"] == 2
    assert result["unfinished_count"] == 0 and not result["ok"]
    again, repeat = _start(restarted)
    assert again == [] and repeat["attempts"] == result["attempts"]
    assert len(cycle.rows()) == 2


def test_new_firing_recovers_prior_crash_before_claiming(cycle):
    from algua.operator.research_cycle import ResearchCycle

    _start(cycle)
    following = ResearchCycle(cycle.conn, cycle.directory, "following-cycle")
    claimed, result = _start(following)
    assert len(claimed) == 2
    assert all(row["outcome"] == "run_error" for row in cycle.rows())
    assert result["research_cycle_id"] == "following-cycle"


@pytest.mark.parametrize("exit_code", [3, 124, 137, 1])
def test_worker_failure_closes_all_claims_despite_partial_report(cycle, tmp_path, exit_code):
    claimed, _ = _start(cycle)
    report = _report(tmp_path, [{"idea_id": claimed[0].id, "outcome": "candidate_preview_pass",
                               "reason": "incomplete worker"}])
    result = cycle.finish(phase="completed", worker_exit=exit_code, report=report)
    assert result["error_count"] == result["terminal_count"] == 2
    assert result["unfinished_count"] == 0 and not result["ok"]
    assert all(row["outcome"] == "run_error" for row in cycle.rows())


def test_duplicate_invalid_missing_and_valid_claims_have_truthful_denominator(cycle, tmp_path):
    from algua.operator.research_cycle import CycleLimits

    claimed, _ = _start(cycle, limits=CycleLimits(max_hypotheses=3))
    row = {"idea_id": claimed[0].id, "outcome": "candidate_preview_pass", "reason": "fixture"}
    report = _report(tmp_path, [row, row, {"idea_id": claimed[1].id, "outcome": "invented"}])
    result = cycle.finish(phase="completed", worker_exit=0, report=report)
    assert result["attempts_total"] == result["error_count"] == 3
    assert result["invalid_count"] == 3 and result["ok_count"] == 0
    assert result["terminal_count"] == 3 and result["unfinished_count"] == 0
    assert not result["ok"]
    assert all(row["outcome"] == "run_error" for row in cycle.rows())


def test_finish_retry_preserves_terminal_outcome_and_evidence(cycle, tmp_path):
    claimed, _ = _start(cycle)
    report = _report(tmp_path, [{"idea_id": i.id, "outcome": "walkforward_refuted",
                               "reason": "fixture evidence"} for i in claimed])
    result = cycle.finish(phase="completed", worker_exit=0, report=report,
                          evidence_ref="fixture://immutable-result")
    retry = cycle.finish(phase="controller_restart", worker_exit=1)
    assert result["ok"] and retry["ok"]
    assert retry["attempts"] == result["attempts"]
    assert len(cycle.rows()) == 2


def test_stale_token_cannot_overwrite_reaped_or_retried_attempt(cycle):
    from datetime import UTC, datetime, timedelta

    from algua.registry.idea_attempts import IdeaAttemptsRepository

    _start(cycle)
    future = datetime.now(UTC) + timedelta(hours=4)
    fresh = IdeaAttemptsRepository(cycle.conn).claim(run_stamp="other-driver", limit=3,
                                                    ttl_minutes=180, now=future)
    tokens = {i.id: i.claim_token for i in fresh}
    result = cycle.finish(phase="controller_restart", worker_exit=1)
    assert result["error_count"] == 2 and result["unfinished_count"] == 0
    assert all(row["outcome"] == "abandoned" for row in cycle.rows())
    assert tokens == {row["id"]: row["claim_token"] for row in cycle.conn.execute(
        "SELECT id, claim_token FROM ideas WHERE claimed_by='other-driver'")}


def test_write_failure_keeps_unfinished_count_and_retry_closes_once(cycle, monkeypatch):
    import sqlite3

    _start(cycle)
    original = cycle.attempts.record_outcome
    with monkeypatch.context() as patch:
        def fail(*args, **kwargs):
            raise sqlite3.OperationalError("trusted fixture write failure")
        patch.setattr(cycle.attempts, "record_outcome", fail)
        result = cycle.finish(phase="setup_failed", worker_exit=1)
    assert not result["ok"] and result["unfinished_count"] == 2
    assert result["terminal_count"] == result["error_count"] == 0
    assert len(result["write_errors"]) == 2
    assert cycle.attempts.record_outcome == original
    retry = cycle.finish(phase="controller_restart", worker_exit=1)
    assert retry["unfinished_count"] == 0 and retry["error_count"] == 2


def test_expired_cycle_does_not_accept_worker_success(cycle, tmp_path, monkeypatch):
    import time

    claimed, _ = _start(cycle)
    report = _report(tmp_path, [{"idea_id": i.id, "outcome": "candidate_preview_pass",
                               "reason": "late"} for i in claimed])
    deadline = json.loads(cycle.path.read_text())["deadline"]
    monkeypatch.setattr(time, "time", lambda: deadline + 1)
    result = cycle.finish(phase="completed", worker_exit=0, report=report)
    assert result["phase"] == "wall_time_exhausted" and result["error_count"] == 2


def test_unknown_cost_stays_null_and_explicit_cap_blocks_claim(cycle):
    from algua.operator.research_cycle import CycleLimits

    claimed, result = _start(cycle, limits=CycleLimits(max_cost=0))
    assert claimed == [] and cycle.rows() == []
    assert not result["ok"] and result["phase"] == "cost_unknown"
    assert result["monetary_cost"] is None and result["cost_gate_passed"] is False
    assert not cycle.finish(phase="pool_empty", worker_exit=0)["ok"]


def test_empty_queue_repeat_is_terminal_without_new_claim(cycle):
    cycle.conn.execute("UPDATE ideas SET status='discarded'")
    cycle.conn.commit()
    claimed, result = _start(cycle)
    assert claimed == [] and result["phase"] == "pool_empty"
    assert result["ok"] and result["attempts_total"] == 0
    assert _start(cycle)[0] == []


@pytest.mark.parametrize("kwargs", [{"max_hypotheses": 0}, {"max_hypotheses": 41},
                                  {"worker_limit": 2}, {"max_wall_seconds": 0},
                                  {"memory_mb": 0}, {"cpu_seconds": -1}, {"file_mb": 0},
                                  {"max_cost": float("nan")}])
def test_finite_resource_limits_fail_closed(kwargs):
    from algua.operator.research_cycle import CycleLimits
    with pytest.raises(ValueError):
        CycleLimits(**kwargs)


def test_trusted_worker_limits_and_timeout_kill_descendants(tmp_path):
    from algua.operator.research_cycle import CycleLimits
    from algua.operator.research_cycle_worker import run_bounded

    evidence = tmp_path / "limits.json"
    script = (
        "import json,resource,sys,time,subprocess\n"
        "from pathlib import Path\n"
        "limits={str(k):resource.getrlimit(k)[0] for k in "
        "[resource.RLIMIT_AS,resource.RLIMIT_CPU,resource.RLIMIT_FSIZE]}\n"
        "Path(sys.argv[1]).write_text(json.dumps(limits))\n"
        "subprocess.Popen([sys.executable,'-c',"
        "'import time;from pathlib import Path;time.sleep(2);Path(\"' + sys.argv[2] + "
        "'\").touch()'],start_new_session=True)\n"
        "time.sleep(20)\n"
    )
    escaped = tmp_path / "escaped"
    limits = CycleLimits(max_wall_seconds=1, cpu_seconds=2, memory_mb=512, file_mb=1)
    code = run_bounded([sys.executable, "-c", script, str(evidence), str(escaped)], limits,
                       grace_seconds=0.1)
    assert code == 124
    import resource
    measured = json.loads(evidence.read_text())
    assert measured == {str(resource.RLIMIT_AS): 512 * 1024**2,
                        str(resource.RLIMIT_CPU): 2, str(resource.RLIMIT_FSIZE): 1024**2}
    import time
    time.sleep(2)
    assert not escaped.exists()


@pytest.mark.parametrize("code", [0, 3, 7])
def test_worker_exit_is_preserved(code):
    from algua.operator.research_cycle import CycleLimits
    from algua.operator.research_cycle_worker import run_bounded
    assert run_bounded([sys.executable, "-c", f"raise SystemExit({code})"],
                       CycleLimits(memory_mb=512)) == code


def test_executable_supervisor_entrypoint_and_bounds():
    prefix = [sys.executable, "-m", "algua.operator.research_cycle_worker",
              "--timeout", "2s", "--hypotheses", "1", "--memory-mb", "512"]
    result = subprocess.run([*prefix, "--", sys.executable, "-c", "raise SystemExit(3)"],
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == 3, result.stderr
    invalid = subprocess.run([*prefix, "--workers", "2", "--", sys.executable,
                             "-c", "print('must not launch')"],
                             capture_output=True, text=True, timeout=10)
    assert invalid.returncode == 2 and invalid.stdout == ""


def test_preview_outcome_stays_held_for_existing_drainer(cycle, tmp_path):
    claimed, _ = _start(cycle)
    report = _report(tmp_path, [{"idea_id": i.id, "outcome": "candidate_preview_pass",
                               "reason": "fixture preview"} for i in claimed])
    result = cycle.finish(phase="completed", worker_exit=0, report=report)
    assert result["ok"] and result["terminal_count"] == 2
    held = cycle.conn.execute("SELECT claim_token FROM ideas WHERE claimed_by=?",
                              (cycle.cycle_id,)).fetchall()
    assert {r[0] for r in held} == {i.claim_token for i in claimed}
    assert _start(cycle)[0] == []
    assert all(row["outcome"] == "candidate_preview_pass" for row in cycle.rows())


def test_claim_ttl_cannot_expire_inside_declared_wall_budget(cycle):
    from algua.operator.research_cycle import CycleLimits
    with pytest.raises(ValueError, match="TTL"):
        _start(cycle, limits=CycleLimits(max_wall_seconds=10801))
    assert cycle.rows() == [] and not cycle.path.exists()


def test_cycle_cli_returns_json_and_nonzero_for_errors(cycle, monkeypatch, tmp_path):
    from typer.testing import CliRunner

    from algua.cli.main import app

    monkeypatch.setenv("ALGUA_DB_PATH", str(tmp_path / "fixture.db"))
    monkeypatch.setenv("ALGUA_DATA_DIR", str(tmp_path))
    runner = CliRunner()
    args = ["research", "idea", "cycle-start", "--run", "cli-cycle", "--limit", "2"]
    started = runner.invoke(app, args)
    assert started.exit_code == 0, started.output
    response = json.loads(started.stdout)
    assert len(response["claimed"]) == 2
    assert response["monetary_cost"] is None and response["cost_gate_passed"] is False
    scratch = tmp_path / "copied-data"
    scratch.mkdir()
    checked = runner.invoke(app, ["research", "idea", "cycle-check", "--run", "cli-cycle",
                                  "--scratch-data", str(scratch),
                                  "--worker-root", str(ROOT)])
    assert checked.exit_code == 0 and json.loads(checked.stdout)["context_verified"]
    (scratch / "manifest.jsonl").write_text("changed inventory")
    refused = runner.invoke(app, ["research", "idea", "cycle-check", "--run", "cli-cycle",
                                  "--scratch-data", str(scratch),
                                  "--worker-root", str(ROOT)])
    assert refused.exit_code == 1 and not json.loads(refused.stdout)["ok"]
    stopped = runner.invoke(app, ["research", "idea", "cycle-finish", "--run", "cli-cycle",
                                  "--phase", "setup_failed", "--worker-exit", "1"])
    assert stopped.exit_code == 1, stopped.output
    assert json.loads(stopped.stdout)["error_count"] == 2
    retry = runner.invoke(app, args)
    assert retry.exit_code == 1 and json.loads(retry.stdout)["claimed"] == []


def test_quick_exit_detached_child_is_owned_and_reaped(tmp_path):
    """Trusted driver exits between polls; its new-session child must not outlive it."""
    import os
    import time

    from algua.operator.research_cycle import CycleLimits
    from algua.operator.research_cycle_worker import run_bounded

    marker, pid_file = tmp_path / "survived", tmp_path / "child.pid"
    child = ("import os,time;from pathlib import Path;"
             f"Path({str(pid_file)!r}).write_text(str(os.getpid()));"
             f"time.sleep(0.5);Path({str(marker)!r}).touch()")
    parent = ("import subprocess,sys;"
              f"subprocess.Popen([sys.executable,'-c',{child!r}],start_new_session=True)")
    assert run_bounded([sys.executable, "-c", parent], CycleLimits(memory_mb=512)) == 0
    time.sleep(0.7)
    # The child can be killed between creating the file and writing its pid.
    text = pid_file.read_text() if pid_file.exists() else ""
    pid = int(text) if text else None
    try:
        assert not marker.exists(), "detached child survived successful supervisor return"
        assert pid is None or not Path(f"/proc/{pid}").exists(), "owned child was not reaped"
    finally:
        if pid is not None:
            try:
                os.kill(pid, 9)
            except ProcessLookupError:
                pass


def test_cycle_cli_subdirectory_retains_required_source_identity(cycle, tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from algua.cli.main import app
    from algua.operator.research_cycle import file_hash

    monkeypatch.setenv("ALGUA_DB_PATH", str(tmp_path / "fixture.db"))
    monkeypatch.setenv("ALGUA_DATA_DIR", str(tmp_path))
    monkeypatch.chdir(ROOT / "algua")
    started = CliRunner().invoke(app, ["research", "idea", "cycle-start", "--run", "subdir",
                                      "--limit", "1"])
    assert started.exit_code == 0, started.output
    metadata = json.loads((tmp_path / "research-cycles/subdir.json").read_text())
    context = metadata["request"]["context"]
    assert context["dependency_hash"] == file_hash(ROOT / "uv.lock")
    assert context["runtime_seam_sha256"] == file_hash(ROOT / ".opencode/scripts/run_agent.sh")


def test_missing_required_source_identity_refuses_before_claim(cycle, tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from algua.cli.main import app
    from algua.operator import research_context

    monkeypatch.setenv("ALGUA_DB_PATH", str(tmp_path / "fixture.db"))
    monkeypatch.setenv("ALGUA_DATA_DIR", str(tmp_path))
    # Simulate a required source unavailable to the identity reader, without altering the tree.
    original = research_context.file_hash
    monkeypatch.setattr(research_context, "file_hash",
                        lambda p: None if p.name == "uv.lock" else original(p))
    result = CliRunner().invoke(app, ["research", "idea", "cycle-start", "--run", "missing-source",
                                     "--limit", "1"])
    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout)["ok"] is False
    assert cycle.conn.execute("SELECT COUNT(*) FROM idea_attempts").fetchone()[0] == 0


def test_cycle_check_requires_actual_worker_checkout(cycle, tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from algua.cli.main import app

    monkeypatch.setenv("ALGUA_DB_PATH", str(tmp_path / "fixture.db"))
    monkeypatch.setenv("ALGUA_DATA_DIR", str(tmp_path))
    runner = CliRunner()
    assert runner.invoke(app, ["research", "idea", "cycle-start", "--run", "actual-worker",
                               "--limit", "1"]).exit_code == 0
    result = runner.invoke(app, ["research", "idea", "cycle-check", "--run", "actual-worker",
                                 "--scratch-data", str(tmp_path)])
    assert result.exit_code != 0, "authority checkout cannot attest an unspecified worker baseline"


def test_cycle_check_binds_actual_checkout_content_before_launch(cycle, tmp_path, monkeypatch):
    import shutil

    from typer.testing import CliRunner

    from algua.cli.main import app

    source = ROOT
    worker = tmp_path / "worker"
    worker.mkdir()
    for directory in ("algua", ".opencode"):
        shutil.copytree(source / directory, worker / directory,
                        ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("uv.lock", "pyproject.toml"):
        shutil.copyfile(source / name, worker / name)
    monkeypatch.setenv("ALGUA_DB_PATH", str(tmp_path / "fixture.db"))
    monkeypatch.setenv("ALGUA_DATA_DIR", str(tmp_path))
    runner = CliRunner()
    assert runner.invoke(app, ["research", "idea", "cycle-start", "--run", "worker-baseline",
                               "--limit", "1"]).exit_code == 0
    args = ["research", "idea", "cycle-check", "--run", "worker-baseline",
            "--scratch-data", str(tmp_path), "--worker-root", str(worker)]
    same = runner.invoke(app, args)
    assert same.exit_code == 0, same.output
    # A numerical module outside the original seven fingerprinted files also binds the baseline.
    with (worker / "algua/backtest/metrics.py").open("a") as stream:
        stream.write("\n# different worker baseline\n")
    drift = runner.invoke(app, args)
    assert drift.exit_code == 1 and "context changed" in drift.stdout
    (worker / "uv.lock").unlink()
    missing = runner.invoke(app, args)
    assert missing.exit_code == 1 and "missing required cycle source" in missing.stdout
    assert cycle.conn.execute("SELECT COUNT(*) FROM idea_attempts").fetchone()[0] == 1
