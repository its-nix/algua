"""Idea-writing agents never read algua-kb/: its outside research covers sealed years (AGENTS.md).

The OpenCode seam (.opencode/scripts/run_agent.sh) replaces algua-kb/ with an empty folder under
bwrap (see tests/test_agent_runtime_seam.py). This test keeps the writers' own prompts and code from
pointing at it: it flags any word "kb" used as a path or name (kb/, /kb, "kb", algua-kb/), except
the wall's own hide line. Neither stops a determined agent from reading git history: it is a guard.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IDEA_WRITERS = [ROOT / ".opencode", ROOT / "algua" / "funnel"]
WALL = re.compile(r'^\s*for _dir in "\$\{REPO_ROOT\}/algua-kb" "\$\{WORKDIR\}/algua-kb"; do$', re.M)
# Any path-like mention: kb/, /kb, "kb", 'kb', algua-kb, or kb at the end of a path or command.
KB = re.compile(r"""(?<![\w-])kb(/|\b(?![\w-]))|algua-kb""")


def test_idea_writer_prompts_and_code_never_reference_algua_kb() -> None:
    hits = []
    for base in IDEA_WRITERS:
        assert base.is_dir(), f"idea-writer folder moved: {base}; update this test"
        for path in base.rglob("*"):
            if path.is_file() and not {"__pycache__", "xdg", "node_modules"} & set(path.parts):
                text = path.read_text(encoding="utf-8", errors="ignore")
                if path.name == "run_agent.sh":  # the wall's own hide lines may name algua-kb/
                    text = WALL.sub("", text)
                if KB.search(text):
                    hits.append(str(path.relative_to(ROOT)))
    assert hits == [], f"idea-writer files reference algua-kb/: {hits}"


def test_the_funnel_jail_never_binds_the_repo_or_algua_kb(monkeypatch, tmp_path) -> None:
    from algua.funnel import jail

    monkeypatch.setattr(jail.shutil, "which", lambda _: "/usr/bin/bwrap")
    funnel = jail.JailedFunnel(panel=tmp_path / "panel", ledger=tmp_path / "ledger" / "l.jsonl")
    idea = str(tmp_path / "idea.py")
    for args in (("check", idea), ("test", idea), ("screen",)):
        cmd = funnel.command(*args)
        binds = {"--ro-bind", "--bind", "--dev-bind"}
        binds |= {f"{b}-try" for b in binds}
        bound = {cmd[i + 1] for i, x in enumerate(cmd) if x in binds}
        assert str(ROOT) not in bound, "binding the repo root would expose algua-kb/"
        kb = ROOT / "algua-kb"
        assert not any(Path(b) == kb or kb in Path(b).parents for b in bound)
        assert not any(Path(b) in ROOT.parents for b in bound), "a parent of the repo exposes it"


def test_the_agent_scripts_stage_named_files_only() -> None:
    """algua-kb/ looks deleted inside the sandbox: a blanket `git add` would commit its deletion.

    Every `git add` in the agent scripts must name quoted variables, and nothing may commit -a."""
    for script in sorted((ROOT / ".opencode" / "scripts").glob("*.sh")):
        for line in script.read_text(encoding="utf-8").splitlines():
            code = line.split("#", 1)[0]
            if re.search(r"\bgit\b.*\bcommit\b.*(\s-\w*a\w*\b|--all)", code):
                raise AssertionError(f"{script.name}: commit -a: {line.strip()}")
            m = re.search(r"\bgit((?:\s+-[cC]\s+\S+)*)\s+add\b(.*)", code)
            if m:
                args = re.split(r";|&&|\|\|", m.group(2))[0].split()
                named = args and all(a.startswith('"$') for a in args)
                assert named, f"{script.name}: git add must name quoted files: {line.strip()}"
