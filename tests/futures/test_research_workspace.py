import os
import subprocess
from hashlib import sha256

import pytest

from algua.futures.research_workspace import AllowedInput, stage_research_workspace


def pin(name, content):
    return AllowedInput(name, sha256(content).hexdigest())


PROGRAM = b"print('synthetic submission')\n"
INPUT = b'{"synthetic":true}\n'


def git(repo, *args, check=True):
    return subprocess.run(
        [
            "git",
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "core.hooksPath=/dev/null",
            *args,
        ],
        cwd=repo,
        capture_output=True,
        check=check,
        env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        | {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull},
    )


def stage(repo, destination, name="src/job.py"):
    return stage_research_workspace(
        repo, destination, program=pin(name, PROGRAM), research_input=pin("partition", INPUT)
    )


def test_only_approved_bytes_visible_from_linked_checkout(tmp_path):
    repo = tmp_path / "source"
    repo.mkdir()
    git(repo, "init")
    (repo / "src").mkdir()
    (repo / "src/job.py").write_bytes(b"synthetic historical outcome")
    git(repo, "add", "src/job.py")
    git(repo, "commit", "-m", "synthetic historical metadata")
    (repo / "src/job.py").write_bytes(PROGRAM)
    (repo / "partition").write_bytes(INPUT)
    (repo / "family-notes").write_text("synthetic tracked outcome")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "synthetic head outcome")
    linked = tmp_path / "linked"
    git(repo, "worktree", "add", "--detach", str(linked))
    assert (linked / ".git").is_file()
    for name in [".hidden-result", "generated.sqlite"]:
        (linked / name).write_text("synthetic private outcome")
    (repo / "sibling-only").write_text("synthetic sibling outcome")

    dest = tmp_path / "research"
    program, data = stage(linked, dest)
    assert sorted(p.name for p in dest.iterdir()) == ["input", "worker.py"]
    assert (program.read_bytes(), data.read_bytes()) == (PROGRAM, INPUT)
    assert git(dest, "rev-parse", "--git-dir", check=False).returncode != 0
    (linked / "partition").write_text("changed after capture")
    assert data.read_bytes() == INPUT
    with pytest.raises(ValueError, match="digest"):
        stage(linked, tmp_path / "mismatched")
    assert not (tmp_path / "mismatched").exists()
    with pytest.raises(ValueError, match="worktrees"):
        stage(linked, repo / "unsafe")


@pytest.mark.parametrize("name", ["../outside", "/absolute", ".git/HEAD", "dir/.hidden", "a//b"])
def test_invalid_selection(tmp_path, name):
    source = tmp_path / "source"
    source.mkdir()
    with pytest.raises(ValueError, match="relative"):
        stage(source, tmp_path / "out", name)


def test_refuse_linked_inputs_and_existing_destination(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (tmp_path / "job.py").write_bytes(PROGRAM)
    (source / "partition").write_bytes(INPUT)
    (source / "alias").symlink_to(tmp_path / "job.py")
    (source / "src").symlink_to(tmp_path, target_is_directory=True)
    dest = tmp_path / "out"
    for name in ("alias", "src/job.py"):
        with pytest.raises(OSError):
            stage(source, dest, name)
    assert not dest.exists()
    dest.mkdir()
    (source / "regular").write_bytes(PROGRAM)
    with pytest.raises(FileExistsError):
        stage(source, dest, "regular")
    assert list(dest.iterdir()) == []
