"""The agent-runtime seam (`.opencode/scripts/run_agent.sh`).

These tests exist because the seam is the ONLY place the repo names a runtime, a model or a
sandbox flag. Before it, each of the three loop drivers embedded its own `codex exec -s ... -c ...`
invocation and the model came from a user-global config file no driver passed — so the runtime was
smeared across three scripts plus an untracked file, and the test suite pinned a vendor's flag
spelling as if it were an invariant.

What is actually invariant is asserted here: one entry point, a hard timeout, a kernel write wall,
no prompt that can block an unattended run, and file delivery of the prompt.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SEAM = REPO / ".opencode" / "scripts" / "run_agent.sh"
# Lives under .opencode/ rather than the repo root: opencode reads either, and the root is
# whitelist-guarded by tests/test_repo_hygiene.py. Verified to resolve from here by a live run.
CONFIG = REPO / ".opencode" / "opencode.json"
AGENTS_DIR = REPO / ".opencode" / "agents"

MODES = ("futures", "funnel")


def _dry(mode: str, **env: str) -> str:
    proc = subprocess.run(
        [str(SEAM), "--mode", mode, "--workdir", str(REPO), "--prompt-file", str(CONFIG),
         "--dry-run"],
        cwd=REPO, capture_output=True, text=True, check=True,
        env={**__import__("os").environ, **env},
    )
    return proc.stdout


def test_seam_exists_and_is_executable():
    assert SEAM.is_file()
    assert SEAM.stat().st_mode & 0o111, "the drivers invoke the seam directly; it must be +x"


@pytest.mark.parametrize("mode", MODES)
def test_every_mode_dry_runs_with_its_bounds(mode: str):
    out = _dry(mode)
    assert out.startswith("would run:")
    assert f"--agent {mode}" in out
    assert "timeout 45m" in out, "an unattended run must always carry a hard wall-clock bound"
    # The prompt rides a FILE. Linux caps a single argv entry at 128 KiB.
    assert " -f " in out
    # MLflow's generated XDG telemetry file must not pollute the pinned source inventory.
    assert "MLFLOW_DISABLE_TELEMETRY=true" in out


def test_no_mode_gets_the_web_search_backend():
    """The futures worker writes idea code from local data only; the seam never exports the search
    backend's env var for it."""
    for mode in MODES:
        assert "OPENCODE_ENABLE_EXA" not in _dry(mode)


def test_the_baseline_config_never_asks():
    """An unattended run that prompts is a run that hangs until its timeout.

    Measured on opencode 1.18.30: `doom_loop` and `external_directory` default to `ask`, and a
    probe run against an exhausted provider produced zero bytes and had to be killed. Every
    baseline value must therefore resolve to allow or deny.
    """
    config = json.loads(CONFIG.read_text())
    for name, value in config["permission"].items():
        assert value != "ask", f"permission {name!r} is 'ask'; an unattended run would block on it"


def test_the_baseline_config_does_not_decide_web_access_globally():
    """Web access must not be set at the top level, in either direction.

    A global `allow` would hand untrusted web text to the loop that writes idea code; web access,
    if a loop ever needs it, is granted per agent.
    """
    config = json.loads(CONFIG.read_text())
    assert "websearch" not in config["permission"]
    assert "webfetch" not in config["permission"]


def test_the_kernel_write_wall_requests_process_and_session_isolation():
    """Tool-level permissions are not a filesystem wall.

    OpenCode's `edit` permission does not stop `bash` from opening an absolute path, and the
    The futures loop legitimately needs bash for `uv run algua`. Codex gave us a real wall
    via `-s workspace-write`; the seam re-imposes one with bwrap so the migration does not quietly
    trade a kernel guarantee for a prompt-level one.
    """
    out = _dry("futures", ALGUA_AGENT_SANDBOX="bwrap")
    assert "bwrap" in out
    assert "--unshare-pid" in out, "host process references must stay outside the sandbox"
    assert "--new-session" in out, "the agent must not inherit the caller's terminal session"
    assert "--ro-bind / /" in out, "everything outside the worktree must be read-only"
    assert f"--bind {REPO} {REPO}" in out, "the worktree itself must stay writable"
    assert "--tmpfs /tmp" in out, "a private /tmp closes the hole the Codex sandbox left open"
    assert f"--tmpfs {REPO}/algua-kb" in out, "algua-kb/ holds outside results on sealed years"


def test_the_knowledge_folder_is_hidden_in_the_worktree_too(tmp_path):
    (tmp_path / "algua-kb").mkdir()
    proc = subprocess.run(
        [str(SEAM), "--mode", "futures", "--workdir", str(tmp_path), "--prompt-file", str(CONFIG),
         "--dry-run"],
        cwd=REPO, capture_output=True, text=True, check=True,
        env={**__import__("os").environ, "ALGUA_AGENT_SANDBOX": "bwrap"},
    )
    assert f"--tmpfs {REPO}/algua-kb" in proc.stdout
    assert f"--tmpfs {tmp_path}/algua-kb" in proc.stdout, "the agent's own worktree has one too"
    # bwrap applies mounts in order: the tmpfs must come after the writable worktree bind.
    out = proc.stdout
    assert out.index(f"--tmpfs {tmp_path}/algua-kb") > out.index(f"--bind {tmp_path} {tmp_path}")


def test_sandbox_can_be_disabled_only_explicitly():
    out = _dry("futures", ALGUA_AGENT_SANDBOX="none")
    assert "bwrap" not in out
    proc = subprocess.run(
        [str(SEAM), "--mode", "futures", "--workdir", str(REPO), "--prompt-file", str(CONFIG),
         "--dry-run"],
        cwd=REPO, capture_output=True, text=True,
        env={**__import__("os").environ, "ALGUA_AGENT_SANDBOX": "bogus"},
    )
    assert proc.returncode == 2, "an unrecognised sandbox mode must fail closed, not fall back"


def test_model_precedence_flag_then_per_mode_then_global_then_config():
    assert "-m x/flag-model" in subprocess.run(
        [str(SEAM), "--mode", "futures", "--workdir", str(REPO), "--prompt-file", str(CONFIG),
         "--model", "x/flag-model", "--dry-run"],
        cwd=REPO, capture_output=True, text=True, check=True).stdout
    assert "-m x/per-mode" in _dry("futures", ALGUA_AGENT_MODEL_FUTURES="x/per-mode")
    assert "-m x/global" in _dry("futures", ALGUA_AGENT_MODEL="x/global")
    # Per-mode beats global.
    out = _dry("futures", ALGUA_AGENT_MODEL="x/global", ALGUA_AGENT_MODEL_FUTURES="x/per-mode")
    assert "-m x/per-mode" in out and "x/global" not in out
    # With nothing set, no -m is passed at all: opencode.json decides, which is where model
    # choices belong. A driver should never have to know one.
    assert " -m " not in _dry("futures")


def test_bad_usage_fails_closed():
    for args in (["--mode", "bogus"], ["--workdir", str(REPO)], ["--mode", "futures"]):
        proc = subprocess.run([str(SEAM), *args, "--dry-run"], cwd=REPO,
                              capture_output=True, text=True)
        assert proc.returncode == 2, f"{args} should be a usage error"


def test_the_drivers_reach_the_runtime_only_through_the_seam():
    """No driver may name the runtime, a model or a sandbox flag itself.

    This is the invariant the whole seam exists for. A driver that shells out to a runtime
    directly re-creates the smear the migration removed, and the next runtime change would once
    again have to touch every script.
    """
    drivers = sorted((REPO / ".opencode" / "scripts").glob("*.sh"))
    assert drivers, "no drivers found"
    for driver in drivers:
        if driver.name == "run_agent.sh":
            continue
        text = driver.read_text()
        assert "opencode run" not in text, f"{driver.name} invokes the runtime directly"
        assert "codex exec" not in text, f"{driver.name} still invokes codex"
        assert "-s workspace-write" not in text, f"{driver.name} names a vendor sandbox flag"


def test_every_referenced_agent_definition_exists():
    for mode in MODES:
        assert (AGENTS_DIR / f"{mode}.md").is_file(), f"seam mode {mode!r} has no agent definition"
# --- A provider rejection the runtime does not fail on (2026-10-16 outage) -------------

# The exact lines opencode wrote when the subscription stopped serving a loop's model.
_REJECTED = (
    'timestamp=2026-10-18T03:00:03.056Z level=ERROR run=2f82410a message="stream error" '
    'providerID=openai modelID=m session.id=s small=false agent=futures mode=primary '
    'error.error="AI_APICallError: Bad Request"\n'
    'Error: Bad Request: {"detail":"The model is not supported when using Codex with a ChatGPT '
    'account."}\n'
)
_TITLE_ONLY = (  # the title agent's own small=true failure is NOT a failed run
    'timestamp=t level=ERROR run=r message="stream error" providerID=openai modelID=m '
    'session.id=s small=true agent=title mode=primary error.error="AI_APICallError: Bad Request"\n'
    "all good\n"
)


def _run_seam(
    tmp_path: Path, runtime_output: str, runtime_rc: int = 0,
) -> subprocess.CompletedProcess[str]:
    import os
    import stat
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "opencode"
    fake.write_text(
        "#!/usr/bin/env bash\ncat <<'EOF'\n" + runtime_output + f"EOF\nexit {runtime_rc}\n")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    work = tmp_path / "work"
    work.mkdir()
    return subprocess.run(
        [str(SEAM), "--mode", "futures", "--workdir", str(work), "--prompt-file", str(CONFIG),
         "--log", str(tmp_path / "agent.log"), "--timeout", "60s"],
        cwd=REPO, capture_output=True, text=True,
        env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}",
             "ALGUA_AGENT_SANDBOX": "none"},
    )


@pytest.mark.slow
def test_a_rejected_primary_stream_fails_the_run_even_when_the_runtime_exits_zero(tmp_path: Path):
    proc = _run_seam(tmp_path, _REJECTED, runtime_rc=0)
    assert proc.returncode == 3, proc.stdout + proc.stderr


@pytest.mark.slow
def test_a_clean_run_still_exits_zero(tmp_path: Path):
    proc = _run_seam(tmp_path, "did the work\n", runtime_rc=0)
    assert proc.returncode == 0, proc.stdout + proc.stderr


@pytest.mark.slow
def test_a_title_agent_error_alone_does_not_fail_the_run(tmp_path: Path):
    proc = _run_seam(tmp_path, _TITLE_ONLY, runtime_rc=0)
    assert proc.returncode == 0, proc.stdout + proc.stderr


@pytest.mark.slow
def test_a_fallback_agent_fails_the_run(tmp_path: Path):
    """Measured on opencode 1.19.5: it answers with its own agent, which has tools, and exits 0."""
    proc = _run_seam(tmp_path, '! agent "futures" not found. Falling back to default agent\nhi\n')
    assert proc.returncode == 2, proc.stdout + proc.stderr


def test_the_agents_are_found_from_any_folder_and_the_funnel_has_no_tools(tmp_path: Path):
    for mode in MODES:
        out = _dry(mode, ALGUA_AGENT_SANDBOX="none")
        assert (f"OPENCODE_CONFIG_DIR={REPO}/.opencode" in out) == (mode == "funnel"), mode
        assert ("OPENCODE_PERMISSION=" in out) == (mode == "funnel"), mode


def test_drive_credentials_never_reach_the_agent(tmp_path):
    """Spec 2026-11-12 §5 / review C1: agents never call Drive. The seam strips the Drive env and
    masks the credential file inside the sandbox, so a prompt-injected agent can neither read the
    refresh token nor make the CLI write the owner's Sheets."""
    cred = tmp_path / "drive.json"
    cred.write_text("{}")
    for mode in MODES:
        out = _dry(mode, ALGUA_AGENT_SANDBOX="bwrap", ALGUA_DRIVE_FOLDER_ID="F",
                   ALGUA_DRIVE_CREDENTIALS=str(cred))
        assert "-u ALGUA_DRIVE_FOLDER_ID -u ALGUA_DRIVE_CREDENTIALS" in out, mode
        assert f"--ro-bind /dev/null {cred}" in out, mode


def test_drive_env_is_stripped_even_without_a_sandbox():
    out = _dry("futures", ALGUA_AGENT_SANDBOX="none", ALGUA_DRIVE_FOLDER_ID="F")
    assert "-u ALGUA_DRIVE_FOLDER_ID -u ALGUA_DRIVE_CREDENTIALS" in out
