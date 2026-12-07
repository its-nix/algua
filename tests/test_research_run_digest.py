"""Tests for the run-research-loop.sh digest/trailer parser (factory slice 3, #536 follow-on).

The trailer parser and the anti-dup reader are Python, EMBEDDED in the bash launcher as heredocs
(the existing pattern this file already used pre-slice-3) rather than a standalone module — so
these tests extract each heredoc's source text directly from the .sh file and run it exactly as
the launcher does (``python3 - <args> <<'PY' ... PY``), via a real subprocess with the same
positional-argv contract. This exercises the ACTUAL code the launcher runs, not a reimplementation
of it, while still being a fast, isolated, no-codex unit test.
"""

from __future__ import annotations

import fcntl
import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from tests._research_driver_source import command_python, function_python

REPO_ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = REPO_ROOT / ".opencode" / "scripts" / "run-research-loop.sh"
_LAUNCHER_TEXT = LAUNCHER.read_text(encoding="utf-8")
_APPEND_DIGEST_SRC = function_python(_LAUNCHER_TEXT, "append_digest")
_RECORD_OUTCOMES_SRC = function_python(_LAUNCHER_TEXT, "record_outcomes")
_ANTI_DUP_SRC = command_python(_LAUNCHER_TEXT, '  ANTI_DUP_TITLES="$(python3 - "${AUTH_DIGEST}"')
_COUNT_ENQUEUED_SRC = command_python(
    _LAUNCHER_TEXT,
    'N_ENQUEUED="$(python3 - "${AUTH_QUEUE}" "${AUTH_QUEUE_LOCK}" "${FINAL_BRANCH}" "${QUEUE_MOD}"')
_SCRATCH_BACKUP_SRC = command_python(
    _LAUNCHER_TEXT, '  python3 - "${AUTH_DB}" "${ALGUA_DB_PATH}"')


def _fence(payload: dict) -> str:
    return "some run report prose\n\n```json\n" + json.dumps(payload) + "\n```\n"


def _run_append_digest(
    tmp_path: Path,
    *,
    trailer: dict | None,
    strategy_names: str = "",
    branch: str = "research-run/20260811-000000",
    stamp: str = "20260811-000000",
    outcome: str = "completed",
    git_root: Path | str = "",
    claimed: list | None = None,
) -> tuple[subprocess.CompletedProcess, Path, Path]:
    """Run the append_digest heredoc with the launcher's exact positional-argv contract.

    ``git_root`` is argv 16: where the run branch lives for the candidate-keyed rename.
    Tests default it to "" (rename disabled) — NEVER the real repo, whose shared ref store could
    hold a genuine research-run branch colliding with a test stamp; rename tests pass an isolated
    throwaway repo instead.

    ``claimed`` is the trailing argv 17: this run's AUTHORITY-SIDE claim result
    (``[{"id": .., "claim_token": ..}]``), which supplies the digest row's ``idea_ids`` and the
    token every idea-bound merge-back candidacy enqueues with."""
    digest_path = tmp_path / "digest.jsonl"
    report_path = tmp_path / "report.md"
    queue_path = tmp_path / "queue.json"
    queue_lock_path = tmp_path / "queue.lock"
    if trailer is not None:
        report_path.write_text(_fence(trailer), encoding="utf-8")
    else:
        report_path.write_text("no trailer here at all\n", encoding="utf-8")
    argv_tail = [
        str(digest_path), outcome, stamp, branch, "a thesis",
        "0", "0", "12", "1", "0",
        str(report_path), strategy_names, str(REPO_ROOT),
        str(queue_path), str(queue_lock_path), str(git_root),
        json.dumps(claimed or []),
    ]
    proc = subprocess.run(
        [sys.executable, "-", *argv_tail],
        input=_APPEND_DIGEST_SRC, capture_output=True, text=True, timeout=30,
    )
    return proc, digest_path, queue_path


def _last_digest_row(digest_path: Path) -> dict:
    lines = digest_path.read_text(encoding="utf-8").strip().splitlines()
    return json.loads(lines[-1])


def _queue_items(queue_path: Path) -> dict:
    if not queue_path.exists():
        return {}
    return json.loads(queue_path.read_text(encoding="utf-8"))["items"]



def _expect_mb(mb: dict, *, idea_id: int | None = None) -> dict:
    """The VALIDATED merge_back the digest row carries: the trailer object with the partition
    attestation keys stripped from eval_context, plus the RESOLVED idea binding."""
    ec = {k: v for k, v in mb["eval_context"].items() if k not in ("windows", "holdout_frac")}
    return {**mb, "eval_context": ec, "idea_id": idea_id}


def _expect_hyp(title: str, *, verdict=None, idea_id=None, outcome=None, reason=None,
                falsification_assessment=None, merge_back=None) -> dict:
    """The full digest hypotheses[] entry shape (trailer v2). Every key is always present; an
    absent trailer field reads as None."""
    return {"title": title, "verdict": verdict, "idea_id": idea_id, "outcome": outcome,
            "reason": reason, "falsification_assessment": falsification_assessment,
            "merge_back": merge_back}


def _ec(**over):
    """A minimal VALID eval_context recipe (mergeback authoritative intake) for trailer tests."""
    ec = {"demo": True, "sweep_grid": {"lookback": [10, 20]}, "rank_by": "mean_sharpe"}
    ec.update(over)
    return ec


def _qualification_result(stamp="fixture", **over):
    return {"ok": False, "research_cycle_id": stamp, "phase": "completed",
            "attempts_total": 1, "terminal_count": 1, "unfinished_count": 0,
            "invalid_count": 0, "error_count": 1, "ok_count": 0, "write_errors": [],
            "attempts": [{"idea_id": 8, "outcome": "integrity_fail"}], **over}


def _completed_bash_digest(tmp_path, *, result=None, worker_exit=0, final_exit=1,
                           trailer=None, timed_out=0):
    """Execute the real Bash caller, including its worker/controller argv wiring."""
    report = tmp_path / "report.md"
    report.write_text(_fence(trailer or {"hypotheses": [{
        "idea_id": 8, "title": "Negative proxy result", "outcome": "integrity_fail",
        "reason": "Known non-PIT qualification refusal", "verdict": "discarded",
        "falsification_assessment": "refuted"}]}))
    result_path = tmp_path / "result.json"
    result_path.write_text(json.dumps(result if result is not None else _qualification_result()))
    start = _LAUNCHER_TEXT.index("append_digest() {")
    end = _LAUNCHER_TEXT.index("\n}\n", _LAUNCHER_TEXT.index("\nPY\n", start)) + 3
    function = _LAUNCHER_TEXT[start:end]
    env = {**os.environ, "AUTH_DIGEST": str(tmp_path / "digest.jsonl"), "STAMP": "fixture",
           "DIGEST_BRANCH": "research-run/fixture", "CATEGORY": "fixture", "rc": str(final_exit),
           "WORKER_EXIT": str(worker_exit), "timed_out": str(timed_out), "wall_s": "12",
           "n_strategy_files": "1", "rate_limited": "0", "DIGEST_REPORT_PATH": str(report),
           "STRATEGY_MODULE_NAMES": "strat_a", "REPO_ROOT": str(REPO_ROOT),
           "AUTH_QUEUE": str(tmp_path / "queue.json"),
           "AUTH_QUEUE_LOCK": str(tmp_path / "queue.lock"),
           "CLAIMED_JSON": json.dumps([{"id": 8, "claim_token": "SYNTHETIC_FIXTURE"}]),
           "CYCLE_RESULT": str(result_path), "CYCLE_CAMPAIGN": ""}
    command = function + '\nappend_digest completed\nprintf "rc=%s\\n" "$rc"'
    proc = subprocess.run(["bash", "-c", command],
                          env=env, capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert f"rc={final_exit}" in proc.stdout
    return _last_digest_row(tmp_path / "digest.jsonl"), tmp_path / "queue.json"


def test_completed_qualification_failure_retains_information_without_candidates(tmp_path):
    row, queue = _completed_bash_digest(tmp_path, trailer={"hypotheses": [{
        "idea_id": 8, "title": "Negative proxy result", "outcome": "integrity_fail",
        "reason": "Non-PIT refusal", "falsification_assessment": "refuted",
        "verdict": "candidate-preview-pass", "merge_back": {
            "strategy": "strat_a", "idea_id": 8, "universe": "fixture",
            "start": "2024-01-01", "end": "2024-06-01", "eval_context": _ec()}}],
        "preview_gate": {"passed": True, "failed_checks": []}})
    assert row["exit_code"] == 1
    assert row["worker_exit_code"] == 0
    assert row["trailer_parse_error"] is False
    assert row["hypotheses"] == [_expect_hyp(
        "Negative proxy result", idea_id=8, outcome="integrity_fail", reason="Non-PIT refusal",
        falsification_assessment="refuted")]
    assert row["preview_gate"] is None and not queue.exists()
    anti_dup = subprocess.run([sys.executable, "-", str(tmp_path / "digest.jsonl")],
                              input=_ANTI_DUP_SRC, text=True, capture_output=True, timeout=10)
    assert json.loads(anti_dup.stdout) == ["Negative proxy result"]


@pytest.mark.parametrize("over,worker,code", [
    ({}, 124, 124), ({}, 3, 3), ({}, 0, 3),
    ({"write_errors": [{"idea_id": 8, "error": "FIXTURE"}]}, 0, 1),
    ({"unfinished_count": 1, "terminal_count": 0}, 0, 1),
    ({"error_count": 0}, 0, 1), ({"research_cycle_id": "wrong"}, 0, 1),
    ({"attempts": [{"idea_id": 9, "outcome": "integrity_fail"}]}, 0, 1),
    ({"attempts": [{"idea_id": 8, "outcome": "run_error"}]}, 0, 1),
])
def test_failed_completion_does_not_retain_success_information(tmp_path, over, worker, code):
    row, queue = _completed_bash_digest(
        tmp_path, result=_qualification_result(**over), worker_exit=worker, final_exit=code)
    assert row["hypotheses"] == [] and row["preview_gate"] is None
    assert not queue.exists()


def test_qualification_failure_with_malformed_report_stays_unverified(tmp_path):
    row, queue = _completed_bash_digest(tmp_path, trailer={"hypotheses": [3]})
    assert row["trailer_parse_error"] is True
    assert row["hypotheses"] == [] and not queue.exists()


# --- (a) basic parse: verdict + validated merge_back on a matching strategy ---------------------


def test_parses_verdict_and_validated_merge_back(tmp_path):
    trailer = {
        "hypotheses": [{
            "title": "Momentum thing", "verdict": "candidate-preview-pass",
            "merge_back": {"strategy": "strat_a", "universe": "sp500",
                           "start": "2024-01-01", "end": "2024-06-01",
                           "eval_context": _ec()},
        }],
        "preview_gate": {"passed": True, "failed_checks": []},
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a")
    assert proc.returncode == 0, proc.stderr

    row = _last_digest_row(digest_path)
    assert row["hypotheses"] == [_expect_hyp(
        "Momentum thing", verdict="candidate-preview-pass",
        merge_back=_expect_mb({"strategy": "strat_a", "universe": "sp500",
                               "start": "2024-01-01", "end": "2024-06-01",
                               "eval_context": _ec()}),
    )]
    assert row["preview_gate"] == {"passed": True, "failed_checks": []}
    assert row["trailer_parse_error"] is False
    assert row["report"] == "research-run/20260811-000000:algua-kb/research-runs/20260811-000000.md"

    items = _queue_items(queue_path)
    assert set(items) == {"strat_a@research-run/20260811-000000"}
    item = items["strat_a@research-run/20260811-000000"]
    assert item["strategy"] == "strat_a"
    assert item["universe"] == "sp500"
    assert item["start"] == "2024-01-01"
    assert item["end"] == "2024-06-01"
    assert item["branch"] == "research-run/20260811-000000"
    assert item["status"] == "pending"
    assert item["attempts"] == 0
    # The canonicalized recipe rides the queue item (validated fail-closed at enqueue).
    assert item["eval_context"] == {"demo": True, "rank_by": "mean_sharpe",
                                    "sweep_grid": {"lookback": [10, 20]}}
    assert "merge-back queue:" in proc.stdout


def test_cycle_identity_uses_explicit_utc_timestamp_and_cost_stays_unknown(tmp_path):
    from datetime import UTC, datetime

    from algua.operator.loop_health import _digest_stamp

    cycle_id = "20261101-120000-unique123"
    proc, digest, _ = _run_append_digest(
        tmp_path, trailer={"hypotheses": [], "preview_gate": None}, stamp=cycle_id)
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest)
    assert row["research_cycle_id"] == cycle_id
    assert row["monetary_cost"] is None and row["cost_status"] == "unknown"
    assert row["cost_gate_passed"] is False
    instant = _digest_stamp(row)
    assert instant is not None and 0 <= (datetime.now(UTC) - instant).total_seconds() < 10


# --- (b) strategy cross-check: reject an unrelated strategy name --------------------------------


def test_merge_back_dropped_when_strategy_not_in_run_commit(tmp_path):
    trailer = {
        "hypotheses": [{
            "title": "Sneaky", "verdict": "candidate-preview-pass",
            "merge_back": {"strategy": "not_my_strategy", "universe": "sp500",
                           "start": "2024-01-01", "end": "2024-06-01",
                           "eval_context": _ec()},
        }],
        "preview_gate": None,
    }
    # This run's own commit only added `strat_a` — `not_my_strategy` must be rejected.
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a")
    assert proc.returncode == 0, proc.stderr

    row = _last_digest_row(digest_path)
    assert row["hypotheses"] == [_expect_hyp("Sneaky", verdict="candidate-preview-pass")]
    assert not queue_path.exists()
    assert "not among this run's own committed" in proc.stdout


# --- (c) same-strategy-twice dedup: first wins ---------------------------------------------------


def test_duplicate_strategy_in_one_run_keeps_first(tmp_path):
    mb = {"strategy": "strat_a", "universe": "sp500", "start": "2024-01-01",
          "end": "2024-06-01", "eval_context": _ec()}
    mb2 = {"strategy": "strat_a", "universe": "nasdaq100", "start": "2024-02-01",
           "end": "2024-07-01", "eval_context": _ec()}
    trailer = {
        "hypotheses": [
            {"title": "First", "verdict": "candidate-preview-pass", "merge_back": mb},
            {"title": "Second", "verdict": "candidate-preview-pass", "merge_back": mb2},
        ],
        "preview_gate": None,
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a")
    assert proc.returncode == 0, proc.stderr

    row = _last_digest_row(digest_path)
    assert row["hypotheses"][0]["merge_back"] == _expect_mb(mb)
    assert row["hypotheses"][1]["merge_back"] is None  # second dropped, first wins
    items = _queue_items(queue_path)
    assert len(items) == 1
    assert items["strat_a@research-run/20260811-000000"]["universe"] == "sp500"
    assert "duplicate merge_back.strategy" in proc.stdout


# --- (d) format-validation rejections ------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_field,bad_value",
    [
        ("strategy", "not-a-valid-name!"),
        ("universe", "bad universe with spaces"),
        ("start", "01-01-2024"),
        ("end", "2024/06/01"),
    ],
)
def test_format_rejections_drop_candidacy_not_the_run(tmp_path, bad_field, bad_value):
    mb = {"strategy": "strat_a", "universe": "sp500", "start": "2024-01-01",
          "end": "2024-06-01", "eval_context": _ec()}
    mb[bad_field] = bad_value
    trailer = {
        "hypotheses": [{"title": "Bad", "verdict": "candidate-preview-pass", "merge_back": mb}],
        "preview_gate": None,
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a")
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest_path)
    assert row["hypotheses"][0]["merge_back"] is None
    assert not queue_path.exists()


def test_start_after_end_rejected(tmp_path):
    mb = {"strategy": "strat_a", "universe": "sp500", "start": "2024-06-01",
          "end": "2024-01-01", "eval_context": _ec()}
    trailer = {
        "hypotheses": [
            {"title": "Backwards", "verdict": "candidate-preview-pass", "merge_back": mb}],
        "preview_gate": None,
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a")
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest_path)
    assert row["hypotheses"][0]["merge_back"] is None
    assert not queue_path.exists()


def test_end_after_today_rejected(tmp_path):
    mb = {"strategy": "strat_a", "universe": "sp500", "start": "2024-01-01",
          "end": "2099-01-01", "eval_context": _ec()}
    trailer = {
        "hypotheses": [{"title": "Future", "verdict": "candidate-preview-pass", "merge_back": mb}],
        "preview_gate": None,
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a")
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest_path)
    assert row["hypotheses"][0]["merge_back"] is None
    assert not queue_path.exists()


# --- (e) silent-drop-not-abort: one bad + one good hypothesis in the same run --------------------


def test_one_bad_one_good_hypothesis_still_completes_and_enqueues_the_good_one(tmp_path):
    good = {"strategy": "strat_a", "universe": "sp500", "start": "2024-01-01",
            "end": "2024-06-01", "eval_context": _ec()}
    bad = {"strategy": "strat_b", "universe": "bad universe", "start": "2024-01-01",
           "end": "2024-06-01", "eval_context": _ec()}
    trailer = {
        "hypotheses": [
            {"title": "Good one", "verdict": "candidate-preview-pass", "merge_back": good},
            {"title": "Bad one", "verdict": "candidate-preview-pass", "merge_back": bad},
        ],
        "preview_gate": {"passed": True, "failed_checks": []},
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a,strat_b")
    assert proc.returncode == 0, proc.stderr

    row = _last_digest_row(digest_path)
    assert row["trailer_parse_error"] is False
    assert len(row["hypotheses"]) == 2
    assert row["hypotheses"][0]["merge_back"] == _expect_mb(good)
    assert row["hypotheses"][1]["merge_back"] is None

    items = _queue_items(queue_path)
    assert set(items) == {"strat_a@research-run/20260811-000000"}


# --- (f) discarded/error verdicts never read merge_back at all -----------------------------------


def test_merge_back_ignored_for_non_pass_verdicts(tmp_path):
    trailer = {
        "hypotheses": [
            {"title": "Discarded", "verdict": "discarded",
             "merge_back": {"strategy": "strat_a", "universe": "sp500",
                             "start": "2024-01-01", "end": "2024-06-01"}},
            {"title": "Errored", "verdict": "error", "merge_back": None},
        ],
        "preview_gate": None,
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a")
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest_path)
    assert row["hypotheses"][0]["merge_back"] is None
    assert row["hypotheses"][1]["merge_back"] is None
    assert not queue_path.exists()


# --- (g) invalid verdict enum invalidates the WHOLE trailer (strict, like `title`) ---------------


def test_invalid_verdict_value_invalidates_whole_trailer(tmp_path):
    trailer = {
        "hypotheses": [{"title": "Weird", "verdict": "sort-of-passed", "merge_back": None}],
        "preview_gate": None,
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a")
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest_path)
    assert row["hypotheses"] == []
    assert row["preview_gate"] is None
    assert row["trailer_parse_error"] is True
    assert not queue_path.exists()


# --- (h) legacy bare-string hypothesis entries still parse (verdict/merge_back absent) -----------


def test_bare_string_hypothesis_entries_still_parse(tmp_path):
    trailer = {"hypotheses": ["an old-style bare string hypothesis"], "preview_gate": None}
    proc, digest_path, _queue_path = _run_append_digest(tmp_path, trailer=trailer)
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest_path)
    assert row["hypotheses"] == [_expect_hyp("an old-style bare string hypothesis")]
    assert row["trailer_parse_error"] is False


# --- (i) missing verdict key (mid-rollout tolerance) is lenient, not an error ---------------------


def test_missing_verdict_key_is_lenient_not_an_error(tmp_path):
    trailer = {"hypotheses": [{"title": "No verdict field"}], "preview_gate": None}
    proc, digest_path, _queue_path = _run_append_digest(tmp_path, trailer=trailer)
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest_path)
    assert row["hypotheses"] == [_expect_hyp("No verdict field")]
    assert row["trailer_parse_error"] is False


# --- (j) no trailer at all: unaffected pre-existing behavior --------------------------------------


def test_no_trailer_present_yields_empty_hypotheses_and_parse_error(tmp_path):
    proc, digest_path, queue_path = _run_append_digest(tmp_path, trailer=None)
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest_path)
    assert row["hypotheses"] == []
    assert row["preview_gate"] is None
    assert row["trailer_parse_error"] is True
    assert not queue_path.exists()


# --- (k) report path reflects the algua-kb/research-runs/<stamp>.md migration ------------------


def test_report_field_uses_kb_research_runs_path(tmp_path):
    proc, digest_path, _queue_path = _run_append_digest(
        tmp_path, trailer={"hypotheses": [], "preview_gate": None},
        branch="research-run/20301231-235959", stamp="20301231-235959")
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest_path)
    assert row["report"] == "research-run/20301231-235959:algua-kb/research-runs/20301231-235959.md"
    assert "run-report.md" not in row["report"]


# --- (l) a non-completed outcome never touches the trailer/queue at all ---------------------------


def test_setup_failed_outcome_skips_trailer_and_queue(tmp_path):
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer={"hypotheses": [{"title": "x", "verdict": "discarded"}]},
        outcome="setup_failed", branch="")
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest_path)
    assert row["hypotheses"] == []
    assert row["preview_gate"] is None
    assert row["trailer_parse_error"] is None
    assert row["report"] is None
    assert not queue_path.exists()


# --- (m) ADDED-only strategy cross-check: a real git commit, not a reimplementation --------------
#
# `run-research-loop.sh` computes the cross-check set (STRATEGY_MODULE_NAMES) from
# `git diff-tree --no-commit-id --name-only --diff-filter=A -r HEAD -- algua/strategies` — the
# EXACT command copied below, run against a REAL throwaway git repo/commit, never a
# reimplementation of git's diff semantics. A file this run's commit only MODIFIES (a pre-existing
# strategy module) must NOT satisfy the cross-check — that's exactly the "agent nominates an
# unrelated pre-existing strategy" case the check exists to catch, just disguised as a diff instead
# of an untouched file.


def _git(*args: str, cwd: Path) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def _init_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git("init", "-q", cwd=repo)
    _git("config", "user.email", "test@example.com", cwd=repo)
    _git("config", "user.name", "Test", cwd=repo)
    return repo


def _compute_added_strategy_module_names(repo_dir: Path) -> str:
    """The EXACT `git diff-tree` invocation run-research-loop.sh uses (see its "ADDED-only" comment
    block, near the STRATEGY_FILE_LIST assignment) to build the cross-check set for HEAD — executed
    here against a real git repo/commit, not reimplemented."""
    result = subprocess.run(
        ["git", "-C", str(repo_dir), "diff-tree", "--no-commit-id", "--name-only",
         "--diff-filter=A", "-r", "HEAD", "--", "algua/strategies"],
        capture_output=True, text=True, check=True,
    )
    files = [line for line in result.stdout.splitlines() if line.strip()]
    return ",".join(Path(f).stem for f in files)


def test_git_diff_filter_a_accepts_a_truly_added_strategy_file(tmp_path):
    repo = _init_repo(tmp_path)
    (repo / "README.md").write_text("seed\n", encoding="utf-8")
    _git("add", ".", cwd=repo)
    _git("commit", "-q", "-m", "seed", cwd=repo)

    strat_dir = repo / "algua" / "strategies" / "family"
    strat_dir.mkdir(parents=True)
    (strat_dir / "new_strat.py").write_text("CONFIG = {}\n", encoding="utf-8")
    _git("add", "algua/strategies", cwd=repo)
    _git("commit", "-q", "-m", "research-run: author new_strat", cwd=repo)

    strategy_names = _compute_added_strategy_module_names(repo)
    assert strategy_names == "new_strat"

    trailer = {
        "hypotheses": [{
            "title": "Added strategy", "verdict": "candidate-preview-pass",
            "merge_back": {"strategy": "new_strat", "universe": "sp500",
                           "start": "2024-01-01", "end": "2024-06-01",
                           "eval_context": _ec()},
        }],
        "preview_gate": {"passed": True, "failed_checks": []},
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names=strategy_names)
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest_path)
    assert row["hypotheses"][0]["merge_back"] == _expect_mb({
        "strategy": "new_strat", "universe": "sp500", "start": "2024-01-01", "end": "2024-06-01",
        "eval_context": _ec(),
    })
    items = _queue_items(queue_path)
    assert set(items) == {"new_strat@research-run/20260811-000000"}


def test_git_diff_filter_a_rejects_a_merely_modified_pre_existing_strategy_file(tmp_path):
    repo = _init_repo(tmp_path)
    strat_dir = repo / "algua" / "strategies" / "family"
    strat_dir.mkdir(parents=True)
    (strat_dir / "existing_strat.py").write_text("CONFIG = {}\n", encoding="utf-8")
    _git("add", ".", cwd=repo)
    _git("commit", "-q", "-m", "seed existing_strat", cwd=repo)

    # THIS run's commit only MODIFIES the pre-existing file — never adds anything.
    (strat_dir / "existing_strat.py").write_text("CONFIG = {}\nEXTRA = 1\n", encoding="utf-8")
    _git("add", "algua/strategies", cwd=repo)
    _git("commit", "-q", "-m", "research-run: tweak existing_strat", cwd=repo)

    strategy_names = _compute_added_strategy_module_names(repo)
    assert strategy_names == ""  # nothing ADDED by this commit

    trailer = {
        "hypotheses": [{
            "title": "Nominates a merely-modified pre-existing strategy",
            "verdict": "candidate-preview-pass",
            "merge_back": {"strategy": "existing_strat", "universe": "sp500",
                           "start": "2024-01-01", "end": "2024-06-01"},
        }],
        "preview_gate": {"passed": True, "failed_checks": []},
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names=strategy_names)
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest_path)
    assert row["hypotheses"][0]["merge_back"] is None  # dropped silently, run still completes
    assert not queue_path.exists()
    assert "not among this run's own committed" in proc.stdout


# --- anti-dup reader: backward-compat over BOTH bare-string and object-shaped digest lines --------


def _run_anti_dup(digest_path: Path) -> list[str]:
    proc = subprocess.run(
        [sys.executable, "-", str(digest_path)],
        input=_ANTI_DUP_SRC, capture_output=True, text=True, timeout=30, check=True,
    )
    return json.loads(proc.stdout)


def test_anti_dup_reads_both_old_bare_string_and_new_object_shaped_lines(tmp_path):
    digest_path = tmp_path / "digest.jsonl"
    old_row = {"hypotheses": ["an old bare-string title"], "preview_gate": None}
    new_row = {
        "hypotheses": [{"title": "a new object-shaped title", "verdict": "discarded",
                         "merge_back": None}],
        "preview_gate": None,
    }
    digest_path.write_text(
        json.dumps(old_row) + "\n" + json.dumps(new_row) + "\n", encoding="utf-8")

    titles = _run_anti_dup(digest_path)

    assert "an old bare-string title" in titles
    assert "a new object-shaped title" in titles


# --- (k) eval_context (mergeback authoritative intake) producer-side rules -----------------------


def test_merge_back_without_eval_context_is_dropped(tmp_path):
    mb = {"strategy": "strat_a", "universe": "sp500", "start": "2024-01-01", "end": "2024-06-01"}
    trailer = {
        "hypotheses": [{"title": "No recipe", "verdict": "candidate-preview-pass",
                        "merge_back": mb}],
        "preview_gate": None,
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a")
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest_path)
    assert row["hypotheses"][0]["merge_back"] is None
    assert not queue_path.exists()
    assert "eval_context missing" in proc.stdout


@pytest.mark.parametrize("attest", [{"windows": 6}, {"holdout_frac": 0.3},
                                    {"windows": 3, "holdout_frac": 0.2}])
def test_non_default_preview_partition_is_rejected(tmp_path, attest):
    # The producer REFUSES a candidate whose scratch preview deviated from the strict-agent
    # defaults (windows=4, holdout_frac=0.2) — the authoritative run must evaluate the same
    # partition the preview claimed.
    mb = {"strategy": "strat_a", "universe": "sp500", "start": "2024-01-01",
          "end": "2024-06-01", "eval_context": _ec(**attest)}
    trailer = {
        "hypotheses": [{"title": "Repartitioned", "verdict": "candidate-preview-pass",
                        "merge_back": mb}],
        "preview_gate": None,
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a")
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest_path)
    assert row["hypotheses"][0]["merge_back"] is None
    assert not queue_path.exists()
    assert "strict-agent defaults" in proc.stdout


def test_default_partition_attestation_is_accepted_and_stripped(tmp_path):
    # Declaring the exact defaults is accepted — and the attestation keys are STRIPPED before
    # enqueue (windows/holdout_frac are never transported; the drainer pins the defaults).
    mb = {"strategy": "strat_a", "universe": "sp500", "start": "2024-01-01",
          "end": "2024-06-01", "eval_context": _ec(windows=4, holdout_frac=0.2)}
    trailer = {
        "hypotheses": [{"title": "Defaults", "verdict": "candidate-preview-pass",
                        "merge_back": mb}],
        "preview_gate": None,
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a")
    assert proc.returncode == 0, proc.stderr
    items = _queue_items(queue_path)
    item = items["strat_a@research-run/20260811-000000"]
    assert "windows" not in item["eval_context"]
    assert "holdout_frac" not in item["eval_context"]
    assert item["eval_context"]["sweep_grid"] == {"lookback": [10, 20]}


def test_invalid_eval_context_fails_closed_at_enqueue(tmp_path):
    # A shape-invalid recipe passes the producer's presence check but is rejected FAIL-CLOSED by
    # mergeback_queue.validate_eval_context inside enqueue — loud warning, no queue item.
    mb = {"strategy": "strat_a", "universe": "sp500", "start": "2024-01-01",
          "end": "2024-06-01",
          "eval_context": {"demo": True, "sweep_grid": {}, "rank_by": "mean_sharpe"}}
    trailer = {
        "hypotheses": [{"title": "Empty grid", "verdict": "candidate-preview-pass",
                        "merge_back": mb}],
        "preview_gate": None,
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a")
    assert proc.returncode == 0, proc.stderr
    assert not queue_path.exists()
    assert "failed to enqueue merge-back candidate" in proc.stdout


# --- candidate-keyed branch rename (runs-worktree lifecycle, #555) --------------------------------
#
# The append_digest heredoc renames research-run/<stamp> -> research-run/<stamp>--<candidates>
# BEFORE the digest row lands and the candidates enqueue, so both always record the FINAL branch.
# Exercised against an isolated throwaway git repo passed as the heredoc's git_root argv (see
# _run_append_digest: the default "" disables the rename so no other test can touch a real branch).


def _rename_repo(tmp_path: Path, *, with_branch: bool = True,
                 stamp: str = "20260811-000000") -> Path:
    repo = _init_repo(tmp_path)
    (repo / "seed.txt").write_text("seed\n", encoding="utf-8")
    _git("add", ".", cwd=repo)
    _git("commit", "-q", "-m", "seed", cwd=repo)
    if with_branch:
        _git("branch", f"research-run/{stamp}", cwd=repo)
    return repo


def _branches(repo: Path) -> set[str]:
    out = subprocess.run(
        ["git", "-C", str(repo), "for-each-ref", "--format=%(refname:short)", "refs/heads"],
        capture_output=True, text=True, check=True).stdout
    return set(out.splitlines())


def test_candidates_rename_branch_and_digest_and_queue_carry_final_name(tmp_path):
    repo = _rename_repo(tmp_path)
    trailer = {
        "hypotheses": [
            {"title": "A", "verdict": "candidate-preview-pass",
             "merge_back": {"strategy": "strat_a", "universe": "sp500",
                            "start": "2024-01-01", "end": "2024-06-01", "eval_context": _ec()}},
            {"title": "B", "verdict": "candidate-preview-pass",
             "merge_back": {"strategy": "strat_b", "universe": "sp500",
                            "start": "2024-01-01", "end": "2024-06-01", "eval_context": _ec()}},
        ],
        "preview_gate": {"passed": True, "failed_checks": []},
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a,strat_b", git_root=repo)
    assert proc.returncode == 0, proc.stderr

    final = "research-run/20260811-000000--strat_a+strat_b"
    assert f"run branch renamed: research-run/20260811-000000 -> {final}" in proc.stdout
    # The git branch itself was renamed (old name gone).
    assert final in _branches(repo)
    assert "research-run/20260811-000000" not in _branches(repo)
    # The digest row records the FINAL branch, report ref included.
    row = _last_digest_row(digest_path)
    assert row["branch"] == final
    assert row["report"] == f"{final}:algua-kb/research-runs/20260811-000000.md"
    # Every enqueue used the FINAL branch too.
    items = _queue_items(queue_path)
    assert set(items) == {f"strat_a@{final}", f"strat_b@{final}"}
    assert all(item["branch"] == final for item in items.values())


def test_no_candidates_means_no_rename(tmp_path):
    repo = _rename_repo(tmp_path)
    trailer = {
        "hypotheses": [{"title": "Nope", "verdict": "discarded", "merge_back": None}],
        "preview_gate": {"passed": False, "failed_checks": ["holdout_sharpe_floor"]},
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a", git_root=repo)
    assert proc.returncode == 0, proc.stderr
    assert "run branch renamed" not in proc.stdout
    assert "research-run/20260811-000000" in _branches(repo)  # untouched, stamp-only
    assert _last_digest_row(digest_path)["branch"] == "research-run/20260811-000000"
    assert not queue_path.exists()


def test_rename_failure_keeps_old_branch_everywhere(tmp_path):
    # The branch does NOT exist in git_root -> `git branch -m` fails -> the OLD name is kept and
    # is what the digest row + enqueue record (they always describe the branch that exists).
    repo = _rename_repo(tmp_path, with_branch=False)
    trailer = {
        "hypotheses": [{"title": "A", "verdict": "candidate-preview-pass",
                        "merge_back": {"strategy": "strat_a", "universe": "sp500",
                                       "start": "2024-01-01", "end": "2024-06-01",
                                       "eval_context": _ec()}}],
        "preview_gate": None,
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a", git_root=repo)
    assert proc.returncode == 0, proc.stderr
    assert "WARNING: branch rename" in proc.stdout
    row = _last_digest_row(digest_path)
    assert row["branch"] == "research-run/20260811-000000"
    items = _queue_items(queue_path)
    assert set(items) == {"strat_a@research-run/20260811-000000"}


def test_rename_respects_the_name_cap(tmp_path):
    # 4 candidates -> only the first 3 names ride the branch (compute_run_branch_name's cap).
    repo = _rename_repo(tmp_path)
    names = ["strat_a", "strat_b", "strat_c", "strat_d"]
    trailer = {
        "hypotheses": [
            {"title": f"H {n}", "verdict": "candidate-preview-pass",
             "merge_back": {"strategy": n, "universe": "sp500",
                            "start": "2024-01-01", "end": "2024-06-01", "eval_context": _ec()}}
            for n in names
        ],
        "preview_gate": None,
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names=",".join(names), git_root=repo)
    assert proc.returncode == 0, proc.stderr
    final = "research-run/20260811-000000--strat_a+strat_b+strat_c"
    assert final in _branches(repo)
    # ALL FOUR candidates still enqueue — the cap trims the branch NAME, never the queue.
    items = _queue_items(queue_path)
    assert set(items) == {f"{n}@{final}" for n in names}


# --- end-of-run enqueued-candidate counter: the zero-candidate removal signal -------------------


def _run_count_enqueued(queue_path: Path, lock_path: Path, branch: str) -> str:
    proc = subprocess.run(
        [sys.executable, "-", str(queue_path), str(lock_path), branch,
         str(REPO_ROOT / ".opencode" / "scripts" / "mergeback_queue.py")],
        input=_COUNT_ENQUEUED_SRC, capture_output=True, text=True, timeout=30, check=True,
    )
    return proc.stdout.strip()


def test_count_enqueued_counts_only_items_on_the_final_branch(tmp_path):
    trailer = {
        "hypotheses": [{"title": "A", "verdict": "candidate-preview-pass",
                        "merge_back": {"strategy": "strat_a", "universe": "sp500",
                                       "start": "2024-01-01", "end": "2024-06-01",
                                       "eval_context": _ec()}}],
        "preview_gate": None,
    }
    proc, _digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a")
    assert proc.returncode == 0, proc.stderr
    lock_path = tmp_path / "queue.lock"
    assert _run_count_enqueued(queue_path, lock_path, "research-run/20260811-000000") == "1"
    assert _run_count_enqueued(queue_path, lock_path, "research-run/29990101-000000") == "0"


def test_count_enqueued_missing_queue_file_counts_zero(tmp_path):
    assert _run_count_enqueued(
        tmp_path / "absent.json", tmp_path / "absent.lock", "research-run/20260811-000000") == "0"


def test_rename_updates_a_checked_out_worktree_head(tmp_path):
    # The PRODUCTION shape: the run branch is CHECKED OUT in the run worktree when the rename
    # fires from the main repo — git renames the ref AND updates the per-worktree HEAD, which is
    # exactly what the launcher's FINAL_BRANCH re-read (`git -C $WORKTREE branch --show-current`)
    # depends on.
    repo = _rename_repo(tmp_path, with_branch=False)
    worktree = repo / ".runs" / "20260811-000000"
    subprocess.run(
        ["git", "-C", str(repo), "worktree", "add", "-b", "research-run/20260811-000000",
         str(worktree)],
        check=True, capture_output=True)

    trailer = {
        "hypotheses": [{"title": "A", "verdict": "candidate-preview-pass",
                        "merge_back": {"strategy": "strat_a", "universe": "sp500",
                                       "start": "2024-01-01", "end": "2024-06-01",
                                       "eval_context": _ec()}}],
        "preview_gate": None,
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a", git_root=repo)
    assert proc.returncode == 0, proc.stderr

    final = "research-run/20260811-000000--strat_a"
    assert f"run branch renamed: research-run/20260811-000000 -> {final}" in proc.stdout
    head = subprocess.run(
        ["git", "-C", str(worktree), "branch", "--show-current"],
        capture_output=True, text=True, check=True).stdout.strip()
    assert head == final  # the worktree's HEAD followed the rename
    assert _last_digest_row(digest_path)["branch"] == final
    assert set(_queue_items(queue_path)) == {f"strat_a@{final}"}


def test_count_enqueued_prints_minus_one_when_the_queue_lock_is_held(tmp_path):
    # FAIL CLOSED: a QueueLockTimeout (a concurrent drain holding the queue lock) must NOT read as
    # "zero candidates" — that would remove the worktree of a run WITH pending items. The heredoc
    # prints -1 and the launcher's shell keeps the worktree for anything other than a literal "0".
    trailer = {
        "hypotheses": [{"title": "A", "verdict": "candidate-preview-pass",
                        "merge_back": {"strategy": "strat_a", "universe": "sp500",
                                       "start": "2024-01-01", "end": "2024-06-01",
                                       "eval_context": _ec()}}],
        "preview_gate": None,
    }
    proc, _digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a")
    assert proc.returncode == 0, proc.stderr
    lock_path = tmp_path / "queue.lock"

    with open(lock_path, "a+") as held:
        fcntl.flock(held, fcntl.LOCK_EX)  # another process "owns" the queue for the duration
        out = _run_count_enqueued(queue_path, lock_path, "research-run/20260811-000000")
    assert out == "-1"
    # And once the lock is free again, the same call reports the real (nonzero) count.
    assert _run_count_enqueued(queue_path, lock_path, "research-run/20260811-000000") == "1"


# --- trailer v2 (ideation engine, spec 2026-09-08 §7): idea_id / outcome / reason -----------------


def test_trailer_v2_carries_idea_id_outcome_reason_and_falsification(tmp_path):
    trailer = {
        "hypotheses": [{
            "idea_id": 7, "title": "Momentum thing", "outcome": "walkforward_refuted",
            "reason": "two of four out-of-sample windows were negative",
            "falsification_assessment": "refuted", "verdict": "discarded",
        }],
        "preview_gate": {"passed": False, "failed_checks": ["holdout_sharpe_floor"]},
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, claimed=[{"id": 7, "claim_token": "tok-7"}])
    assert proc.returncode == 0, proc.stderr

    row = _last_digest_row(digest_path)
    assert row["hypotheses"] == [_expect_hyp(
        "Momentum thing", verdict="discarded", idea_id=7, outcome="walkforward_refuted",
        reason="two of four out-of-sample windows were negative",
        falsification_assessment="refuted")]
    assert row["trailer_parse_error"] is False
    # idea_ids come from the DRIVER's own claim result, never from the trailer.
    assert row["idea_ids"] == [7]
    assert not queue_path.exists()


def test_digest_row_idea_ids_come_from_the_claim_not_the_trailer(tmp_path):
    trailer = {"hypotheses": [{"idea_id": 999, "title": "Made up", "outcome": "run_error",
                               "reason": "not claimed"}], "preview_gate": None}
    proc, digest_path, _q = _run_append_digest(
        tmp_path, trailer=trailer,
        claimed=[{"id": 4, "claim_token": "a"}, {"id": 9, "claim_token": "b"}])
    assert proc.returncode == 0, proc.stderr
    assert _last_digest_row(digest_path)["idea_ids"] == [4, 9]


@pytest.mark.parametrize("bad", ["promoted_candidate", "abandoned", "passed", ""])
def test_invalid_outcome_value_invalidates_the_whole_trailer(tmp_path, bad):
    # `promoted_candidate`/`abandoned` are DRIVER-only outcomes — an agent claiming one is
    # malformed output on a strict-schema field that drives a real authority-side write.
    trailer = {"hypotheses": [{"idea_id": 7, "title": "Weird", "outcome": bad}],
               "preview_gate": None}
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, claimed=[{"id": 7, "claim_token": "tok-7"}])
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest_path)
    assert row["hypotheses"] == []
    assert row["trailer_parse_error"] is True
    assert not queue_path.exists()


@pytest.mark.parametrize("field,value", [
    ("idea_id", "7"),                         # a string id, not an int
    ("idea_id", True),                        # a bool is not an id
    ("reason", {"why": "nope"}),              # a non-string reason
    ("falsification_assessment", "maybe"),    # outside the three-value enum
])
def test_malformed_v2_fields_invalidate_the_whole_trailer(tmp_path, field, value):
    h = {"idea_id": 7, "title": "Weird", "outcome": "run_error", "reason": "x"}
    h[field] = value
    proc, digest_path, _q = _run_append_digest(
        tmp_path, trailer={"hypotheses": [h], "preview_gate": None},
        claimed=[{"id": 7, "claim_token": "tok-7"}])
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest_path)
    assert row["hypotheses"] == []
    assert row["trailer_parse_error"] is True


def test_absent_v2_fields_are_lenient_not_an_error(tmp_path):
    # Mid-rollout tolerance, exactly like `verdict`: absent reads as unknown (None).
    proc, digest_path, _q = _run_append_digest(
        tmp_path, trailer={"hypotheses": [{"title": "No v2 fields"}], "preview_gate": None})
    assert proc.returncode == 0, proc.stderr
    row = _last_digest_row(digest_path)
    assert row["hypotheses"] == [_expect_hyp("No v2 fields")]
    assert row["trailer_parse_error"] is False


def test_reason_is_charset_cleaned_and_truncated_to_300(tmp_path):
    trailer = {"hypotheses": [{"idea_id": 7, "title": "Long", "outcome": "run_error",
                               "reason": "<script>" + "x" * 400}], "preview_gate": None}
    proc, digest_path, _q = _run_append_digest(
        tmp_path, trailer=trailer, claimed=[{"id": 7, "claim_token": "tok-7"}])
    assert proc.returncode == 0, proc.stderr
    reason = _last_digest_row(digest_path)["hypotheses"][0]["reason"]
    assert "<" not in reason and ">" not in reason
    assert len(reason) <= 300


# --- merge_back.idea_id rides into the enqueued item, bound to this run's claim token -------------


def test_merge_back_idea_id_and_claim_token_ride_the_queue_item(tmp_path):
    trailer = {
        "hypotheses": [{
            "idea_id": 7, "title": "Passer", "outcome": "candidate_preview_pass",
            "reason": "preview gate passed", "falsification_assessment": "survived",
            "verdict": "candidate-preview-pass",
            "merge_back": {"idea_id": 7, "strategy": "strat_a", "universe": "sp500",
                           "start": "2024-01-01", "end": "2024-06-01", "eval_context": _ec()},
        }],
        "preview_gate": {"passed": True, "failed_checks": []},
    }
    proc, digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a",
        claimed=[{"id": 7, "claim_token": "tok-7"}])
    assert proc.returncode == 0, proc.stderr

    row = _last_digest_row(digest_path)
    assert row["hypotheses"][0]["merge_back"]["idea_id"] == 7
    item = _queue_items(queue_path)["strat_a@research-run/20260811-000000"]
    assert item["idea_id"] == 7
    assert item["claim_token"] == "tok-7"  # looked up from the CLAIM, never read from the trailer


def test_merge_back_idea_id_this_run_never_claimed_drops_the_binding_not_the_candidacy(tmp_path):
    mb = {"idea_id": 999, "strategy": "strat_a", "universe": "sp500", "start": "2024-01-01",
          "end": "2024-06-01", "eval_context": _ec()}
    trailer = {"hypotheses": [{"idea_id": 7, "title": "Passer", "outcome": "candidate_preview_pass",
                               "reason": "preview passed",
                               "verdict": "candidate-preview-pass", "merge_back": mb}],
               "preview_gate": None}
    proc, _digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a",
        claimed=[{"id": 7, "claim_token": "tok-7"}])
    assert proc.returncode == 0, proc.stderr
    assert "is not among this run's claimed ideas" in proc.stdout
    item = _queue_items(queue_path)["strat_a@research-run/20260811-000000"]
    assert item["idea_id"] is None        # binding dropped...
    assert item["claim_token"] is None
    assert item["strategy"] == "strat_a"  # ...but the merge-back still runs


def test_merge_back_without_an_idea_id_enqueues_unbound(tmp_path):
    mb = {"strategy": "strat_a", "universe": "sp500", "start": "2024-01-01",
          "end": "2024-06-01", "eval_context": _ec()}
    trailer = {"hypotheses": [{"title": "Passer", "verdict": "candidate-preview-pass",
                               "merge_back": mb}], "preview_gate": None}
    proc, _digest_path, queue_path = _run_append_digest(
        tmp_path, trailer=trailer, strategy_names="strat_a")
    assert proc.returncode == 0, proc.stderr
    item = _queue_items(queue_path)["strat_a@research-run/20260811-000000"]
    assert item["idea_id"] is None and item["claim_token"] is None


# --- record_outcomes: one `research idea record-outcome` per CLAIMED idea ------------------------


def _fake_uv(tmp_path: Path) -> tuple[Path, Path]:
    """A `uv` shim on PATH that records each invocation's argv + ALGUA_DB_PATH as one JSON line.

    The heredoc resolves `uv` through PATH on purpose, so shadowing it here exercises the REAL
    subprocess wiring (argv shape, env routing) without touching a registry."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "uv-calls.jsonl"
    recorder = tmp_path / "record_call.py"
    recorder.write_text(
        "import json, os, sys\n"
        "SCRATCH = ('UV_CACHE_DIR', 'ALGUA_DATA_DIR', 'ALGUA_KNOWLEDGE_DIR',\n"
        "           'ALGUA_MLFLOW_TRACKING_URI')\n"
        "with open(sys.argv[1], 'a') as f:\n"
        "    f.write(json.dumps({'argv': sys.argv[2:],\n"
        "                        'db': os.environ.get('ALGUA_DB_PATH'),\n"
        "                        'leaked': [k for k in SCRATCH if k in os.environ]}) + '\\n')\n",
        encoding="utf-8")
    fake = bin_dir / "uv"
    fake.write_text(
        f"#!/usr/bin/env bash\nexec {sys.executable} {recorder} {log} \"$@\"\n",
        encoding="utf-8")
    fake.chmod(0o755)
    return bin_dir, log


def _run_record_outcomes(tmp_path: Path, *, claimed: list, report_path: Path | str,
                         rc: str = "0", branch: str = "research-run/20260811-000000",
                         stamp: str = "20260811-000000", phase: str = "completed",
                         auth_db: str = "/auth/algua.db",
                         scratch_env: dict | None = None) -> tuple[subprocess.CompletedProcess,
                                                                   list[dict]]:
    bin_dir, log = _fake_uv(tmp_path)
    proc = subprocess.run(
        [sys.executable, "-", json.dumps(claimed), str(report_path), auth_db, branch, stamp,
         rc, str(tmp_path), phase],
        input=_RECORD_OUTCOMES_SRC, capture_output=True, text=True, timeout=30,
        env={**os.environ, **(scratch_env or {}),
             "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"},
    )
    calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    return proc, calls


def _flags(argv: list[str]) -> dict[str, str]:
    return {argv[i]: argv[i + 1] for i in range(len(argv) - 1) if argv[i].startswith("--")}


def test_record_outcomes_writes_the_trailer_outcome_and_run_error_for_the_missing_idea(tmp_path):
    report = tmp_path / "report.md"
    report.write_text(_fence({
        "hypotheses": [{"idea_id": 7, "title": "Worked it", "outcome": "walkforward_refuted",
                        "reason": "windows disagree", "falsification_assessment": "refuted"}],
        "preview_gate": None,
    }), encoding="utf-8")

    proc, calls = _run_record_outcomes(
        tmp_path, claimed=[{"id": 7, "claim_token": "tok-7"}, {"id": 8, "claim_token": "tok-8"}],
        report_path=report)
    assert proc.returncode == 0, proc.stderr

    assert len(calls) == 2
    first, second = calls
    assert first["argv"][:6] == ["run", "algua", "research", "idea", "record-outcome", "7"]
    assert _flags(first["argv"]) == {
        "--token": "tok-7", "--outcome": "walkforward_refuted", "--reason": "windows disagree",
        "--evidence-ref": "research-run/20260811-000000:algua-kb/research-runs/20260811-000000.md"}
    # The claimed idea the agent never reported on still gets an honest ledger entry.
    assert second["argv"][:6] == ["run", "algua", "research", "idea", "record-outcome", "8"]
    assert _flags(second["argv"])["--outcome"] == "run_error"
    assert _flags(second["argv"])["--reason"] == "missing_from_trailer"
    # Every write is routed at AUTHORITY, never at the run's scratch registry.
    assert {c["db"] for c in calls} == {"/auth/algua.db"}
    assert all(c["leaked"] == [] for c in calls)
    assert "recorded 2/2 claimed idea outcome(s)" in proc.stdout


def test_record_outcomes_without_a_report_records_run_error_with_the_exit_code(tmp_path):
    # The timeout / crash / lock-skip path: no trailer exists, so every claim is released now
    # rather than waiting out the 180-minute claim TTL.
    proc, calls = _run_record_outcomes(
        tmp_path, claimed=[{"id": 7, "claim_token": "tok-7"}], report_path="", rc="124")
    assert proc.returncode == 0, proc.stderr
    assert len(calls) == 1
    flags = _flags(calls[0]["argv"])
    assert flags["--outcome"] == "run_error"
    assert flags["--reason"] == "agent exit 124"


def test_record_outcomes_with_no_exit_code_says_the_run_did_not_complete(tmp_path):
    # skipped_lock: the firing lost the flock race and never started.
    proc, calls = _run_record_outcomes(
        tmp_path, claimed=[{"id": 7, "claim_token": "tok-7"}], report_path="", rc="",
        phase="skipped_lock")
    assert proc.returncode == 0, proc.stderr
    assert _flags(calls[0]["argv"])["--reason"] == "run did not complete"


def test_record_outcomes_on_a_setup_failure_blames_setup_not_codex(tmp_path):
    # The firing never reached the agent, so "agent exit 1" would be a lie in the ledger.
    proc, calls = _run_record_outcomes(
        tmp_path, claimed=[{"id": 7, "claim_token": "tok-7"}], report_path="", rc="1",
        phase="setup_failed")
    assert proc.returncode == 0, proc.stderr
    flags = _flags(calls[0]["argv"])
    assert (flags["--outcome"], flags["--reason"]) == ("run_error", "setup_failed:1")


def test_a_clean_run_with_no_usable_trailer_reads_as_trailer_unparseable(tmp_path):
    # The agent exited 0 but never wrote a parseable v2 trailer — "agent exit 0" would say nothing.
    report = tmp_path / "report.md"
    report.write_text("prose, but no fenced json trailer at all\n", encoding="utf-8")
    proc, calls = _run_record_outcomes(
        tmp_path, claimed=[{"id": 7, "claim_token": "tok-7"}], report_path=report, rc="0")
    assert proc.returncode == 0, proc.stderr
    flags = _flags(calls[0]["argv"])
    assert (flags["--outcome"], flags["--reason"]) == ("run_error", "trailer_unparseable")


def test_record_outcomes_scrubs_the_scratch_routing_from_the_child_env(tmp_path):
    """On the setup_failed / skipped_lock paths these point into a worktree that was never built
    (or was just removed); an AUTHORITY-side write must not be steered by them."""
    scratch = {"UV_CACHE_DIR": "/gone/.uv-cache", "ALGUA_DATA_DIR": "/gone/data",
               "ALGUA_KNOWLEDGE_DIR": "/gone/kb", "ALGUA_MLFLOW_TRACKING_URI": "/gone/mlruns",
               "ALGUA_DB_PATH": "/gone/scratch.db"}
    proc, calls = _run_record_outcomes(
        tmp_path, claimed=[{"id": 7, "claim_token": "tok-7"}], report_path="", rc="1",
        phase="setup_failed", scratch_env=scratch)
    assert proc.returncode == 0, proc.stderr
    assert calls[0]["leaked"] == []                 # every scratch lane removed...
    assert calls[0]["db"] == "/auth/algua.db"       # ...and the DB re-pointed at authority


def test_record_outcomes_ignores_trailer_ids_this_run_never_claimed(tmp_path):
    report = tmp_path / "report.md"
    report.write_text(_fence({
        "hypotheses": [{"idea_id": 999, "title": "Not mine", "outcome": "candidate_preview_pass",
                        "reason": "sneaky"}],
        "preview_gate": None,
    }), encoding="utf-8")
    proc, calls = _run_record_outcomes(
        tmp_path, claimed=[{"id": 7, "claim_token": "tok-7"}], report_path=report)
    assert proc.returncode == 0, proc.stderr
    assert "the trailer reports idea_id 999, which this run never claimed" in proc.stdout
    assert len(calls) == 1
    assert calls[0]["argv"][5] == "7"
    assert _flags(calls[0]["argv"])["--outcome"] == "run_error"


def test_record_outcomes_is_a_no_op_without_claims(tmp_path):
    proc, calls = _run_record_outcomes(tmp_path, claimed=[], report_path="")
    assert proc.returncode == 0, proc.stderr
    assert calls == []


def test_record_outcomes_fails_after_a_failing_record_outcome_call(tmp_path):
    # Continue recording siblings, but a rejected write must fail the firing.
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "uv"
    fake.write_text("#!/usr/bin/env bash\necho 'claim_token_mismatch' >&2\nexit 1\n",
                    encoding="utf-8")
    fake.chmod(0o755)
    proc = subprocess.run(
        [sys.executable, "-", json.dumps([{"id": 7, "claim_token": "tok-7"}]), "", "/auth.db",
         "b", "s", "0", str(tmp_path), "completed"],
        input=_RECORD_OUTCOMES_SRC, capture_output=True, text=True, timeout=30,
        env={**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"},
    )
    assert proc.returncode == 1, proc.stderr
    assert "WARNING: record-outcome failed for idea 7" in proc.stdout
    assert "recorded 0/1 claimed idea outcome(s)" in proc.stdout


def test_record_outcomes_skips_a_claim_with_no_token(tmp_path):
    proc, calls = _run_record_outcomes(
        tmp_path, claimed=[{"id": 7, "claim_token": None}], report_path="")
    assert proc.returncode == 1, proc.stderr
    assert calls == []
    assert "carries no claim token" in proc.stdout


# --- Final fix wave: the prompt projection, the scratch scrub, and the setup trap -----------

LAUNCHER_SRC = LAUNCHER.read_text(encoding="utf-8")


def _claim_projection() -> str:
    """The inline `python3 -c` program that projects CLAIMED_JSON down to what the prompt sees."""
    start = "CLAIMED_PROMPT_JSON=\"$(python3 -c '"
    body = LAUNCHER_SRC.split(start, 1)[1]
    return body.split("\n' \"${CLAIMED_JSON}\")\"", 1)[0]


def test_prompt_gets_a_projection_without_the_claim_token():
    # The claim TOKEN is the driver's record-outcome credential. It must never reach the prompt
    # (the agent's report, transcript and authored files are all places it would leak to), while
    # everything needed to WORK the idea must still ride along.
    assert "${CLAIMED_PROMPT_JSON}" in LAUNCHER_SRC
    keep = re.search(r"KEEP = \((.*?)\)", _claim_projection(), re.DOTALL).group(1)
    assert "claim_token" not in keep and "claimed_by" not in keep
    for field in ("id", "title", "hypothesis", "category", "market", "horizon", "falsification",
                  "inspirations", "required_data", "family"):
        assert f'"{field}"' in keep
    # The GOAL heredoc interpolates the PROJECTION, never the driver's own full list.
    goal = LAUNCHER_SRC.split("read -r -d '' GOAL <<EOF", 1)[1].split("\nEOF\n", 1)[0]
    assert "${CLAIMED_PROMPT_JSON}" in goal and "${CLAIMED_JSON}" not in goal


def test_claim_projection_drops_the_token_and_keeps_the_work_fields():
    claimed = json.dumps([{"id": 7, "title": "t", "hypothesis": "h", "category": "momentum",
                           "market": "us_equities", "horizon": "daily", "falsification": "f",
                           "inspirations": [{"inspiration_id": "2026-09-08-n"}],
                           "required_data": ["ohlcv"], "family": None,
                           "claim_token": "tok-7", "claimed_by": "run-1", "signature": "sig"}])
    proc = subprocess.run([sys.executable, "-c", _claim_projection(), claimed],
                          capture_output=True,
                          text=True, timeout=30, check=True)
    (row,) = json.loads(proc.stdout)
    assert "claim_token" not in row and "claimed_by" not in row and "signature" not in row
    assert row["id"] == 7 and row["category"] == "momentum"
    assert row["inspirations"] == [{"inspiration_id": "2026-09-08-n"}]


def test_scratch_seed_scrubs_the_claim_credentials_from_the_agents_copy(tmp_path):
    # The scratch copy carries this run's claim rows on purpose (the agent must see its ideas as
    # claimed) — but not the TOKEN, which is the driver's authority credential.
    seed_src = _SCRATCH_BACKUP_SRC
    auth = tmp_path / "auth.db"
    conn = sqlite3.connect(auth)
    with conn:
        conn.execute("CREATE TABLE ideas (id INTEGER PRIMARY KEY, claim_token TEXT,"
                     " claimed_by TEXT, claimed_at TEXT)")
        conn.execute("INSERT INTO ideas VALUES (1, 'tok-1', 'run-1', '2026-09-09T00:00:00+00:00')")
    conn.close()
    scratch = tmp_path / "scratch.db"

    proc = subprocess.run([sys.executable, "-", str(auth), str(scratch)], input=seed_src,
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr

    got = sqlite3.connect(scratch).execute(
        "SELECT claim_token, claimed_by, claimed_at FROM ideas").fetchone()
    assert got == (None, None, "2026-09-09T00:00:00+00:00")


def test_scratch_seed_survives_a_cold_start_with_no_ideas_table(tmp_path):
    seed_src = _SCRATCH_BACKUP_SRC
    auth = tmp_path / "auth.db"
    sqlite3.connect(auth).close()
    proc = subprocess.run([sys.executable, "-", str(auth), str(tmp_path / "scratch.db")],
                          input=seed_src, capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr


def test_setup_failure_trap_and_lock_precede_the_claim():
    claim = LAUNCHER_SRC.index('CLAIM_ARGS=(research idea cycle-start')
    arm = LAUNCHER_SRC.index("trap cleanup_setup EXIT")
    lock = LAUNCHER_SRC.index('LOCK="${REPO_ROOT}/data/research-loop.lock"')
    worktree = LAUNCHER_SRC.index('git -C "${REPO_ROOT}" worktree add -b "${BRANCH}"')
    definition = LAUNCHER_SRC.index("cleanup_setup() {")
    assert definition < lock < arm < claim < worktree
    # Finalization stays armed through the worker and is cleared after outcome reconciliation.
    finish = LAUNCHER_SRC.index('record_outcomes "${DIGEST_REPORT_PATH}" completed')
    clear = LAUNCHER_SRC.index("trap - EXIT\nappend_digest completed")
    assert worktree < finish < clear


def test_worker_goal_supplies_claim_and_canonical_memory_guidance():
    start = _LAUNCHER_TEXT.index("read -r -d '' GOAL <<EOF")
    end = _LAUNCHER_TEXT.index("\nEOF\n", start) + len("\nEOF\n")
    result = subprocess.run(
        ["bash", "-c", "STAMP=fixture; CLAIMED_PROMPT_JSON='[]'; "
         "N_HYPOTHESES=1; TIMEOUT=5m; ANTI_DUP_BLOCK=''; "
         + _LAUNCHER_TEXT[start:end] + '\nprintf "%s" "$GOAL"'],
        capture_output=True, text=True, check=True)
    goal = result.stdout
    claim_guidance = next(line for line in goal.splitlines() if "--status claimed" in line)
    assert "do not" in claim_guidance and "supplied idea ids" in claim_guidance
    statuses = ("open", "needs_data", "authored", "refuted", "discarded")
    assert all(status in goal for status in statuses)
    assert "claimed_at" in goal and "metadata" in goal
    # Prior knowledge comes from the registry, not vault index pages nobody maintains.
    assert "research knowledge brief --idea" in goal
    assert "research knowledge search" in goal
    assert "kb/strategies/" not in goal
