"""Verify skill metadata, symlinks, categories and retained user units."""

from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILLS = REPO / ".opencode" / "skills"
SKILL_NAMES = [
    "operating-algua",
    "author-a-strategy",
    "run-the-research-loop",
    "interpret-results",
    "forage-inspirations",
    "leap-hypotheses",
]


def _frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text()
    assert text.startswith("---\n"), f"{path} is missing YAML frontmatter"
    _, front, _body = text.split("---\n", 2)
    out: dict[str, str] = {}
    for line in front.splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            out[key.strip()] = value.strip()
    return out


CATEGORY_SLUGS = [
    "momentum", "mean_reversion", "seasonality", "vol_structure", "liquidity_microstructure",
]

# PARKED categories: removed from the rotation until their data lands, but kept documented in the
# file so restoring one is an uncomment rather than an act of memory.
PARKED_CATEGORY_SLUGS = ["value_quality_proxy", "event_driven", "institutional_flow"]


def test_categories_file_lists_the_active_ideation_categories():
    # The categories file replaced the free-text thesis rotation: `research idea claim`'s
    # round-robin and the forage rotation both key on these slugs.
    path = REPO / ".opencode" / "categories.txt"
    slugs = [line.split()[0] for line in path.read_text().splitlines()
             if line.strip() and not line.lstrip().startswith("#")]
    assert slugs == CATEGORY_SLUGS


def test_parked_categories_stay_documented_in_the_file():
    """A category pulled from the rotation must remain visible with its blocking data kind.

    Deleting the line instead would lose WHY it went, and the next person to widen the funnel has
    to rediscover that `institutional_flow` -- the original 2026-05 thesis -- needs 13F/options
    flow. Restoring one should be an uncomment, not an act of memory.
    """
    text = (REPO / ".opencode" / "categories.txt").read_text()
    for slug in PARKED_CATEGORY_SLUGS:
        assert f"# {slug}" in text, f"parked category {slug} is not documented in categories.txt"


def test_the_thesis_rotation_file_is_gone():
    assert not (REPO / ".opencode" / "research-themes.txt").exists()


def test_every_skill_has_name_and_description_frontmatter():
    for name in SKILL_NAMES:
        fm = _frontmatter(SKILLS / name / "SKILL.md")
        assert fm.get("name") == name, f"{name}: frontmatter name must equal the directory name"
        assert fm.get("description"), f"{name}: frontmatter description is required"


def test_install_user_units_includes_forage_and_leap_pairs():
    # Ideation engine (spec 2026-09-08): forage + leap get the same installer treatment as
    # every other operator unit pair (research/paper/mergeback-drain).
    installer = (REPO / "deploy" / "systemd" / "install-user-units.sh").read_text()
    assert "algua-forage.service" in installer
    assert "algua-forage.timer" in installer
    assert "algua-leap.service" in installer
    assert "algua-leap.timer" in installer


def test_skills_reachable_via_claude_skills_symlinks():
    # Canonical skills live in .opencode/skills/ (Codex). Claude Code reads .claude/skills/,
    # so the same skills serve the co-dev harness too via symlink.
    for name in SKILL_NAMES:
        p = REPO / ".claude/skills" / name / "SKILL.md"
        assert p.exists(), f"{p} not reachable — .claude/skills symlink missing"
