"""Construct the two research-visible B3 files from a trusted explicit allowlist."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from algua.primitives.bounded_file import read_relative_regular


@dataclass(frozen=True)
class AllowedInput:
    """Exact path and SHA-256 approved by the trusted caller before staging."""

    relative: str
    sha256: str

    def capture(self, source: Path) -> bytes:
        parts = self.relative.split("/")
        if any(not part or part.startswith(".") or "\\" in part for part in parts):
            raise ValueError("expected a visible relative input path")
        content = read_relative_regular(source, self.relative, 64 * 1024 * 1024)
        if sha256(content).hexdigest() != self.sha256:
            raise ValueError("research input differs from approved digest")
        return content


def stage_research_workspace(
    source: Path, destination: Path, *, program: AllowedInput, research_input: AllowedInput
) -> tuple[Path, Path]:
    """Return (program, input) for submit_research. Both parent locations are trusted."""
    parent = destination.parent.resolve(strict=True)
    if parent.is_relative_to(source.resolve(strict=True)):
        raise ValueError("stage outside the source tree")
    for ancestor in (parent, *parent.parents):
        marker = ancestor / ".git"
        if (
            marker.exists()
            or marker.is_symlink()
            or ((ancestor / "HEAD").is_file() and (ancestor / "objects").is_dir())
        ):
            raise ValueError("stage outside Git worktrees")

    payloads = (program.capture(source), research_input.capture(source))
    destination.mkdir(mode=0o700)
    paths = (destination / "worker.py", destination / "input")
    for path, payload in zip(paths, payloads, strict=True):
        with path.open("xb") as handle:
            handle.write(payload)
        path.chmod(0o444)
    return paths
