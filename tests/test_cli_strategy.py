import json
from pathlib import Path

import pytest  # noqa: PLC0415
from typer.testing import CliRunner

import algua.strategies  # noqa: PLC0415
from algua.cli.main import app

pytestmark = pytest.mark.serial  # writes into the real algua/ source tree

runner = CliRunner()


def test_strategy_list_includes_bundled():
    result = runner.invoke(app, ["strategy", "list"])
    assert result.exit_code == 0, result.stdout
    assert "cross_sectional_momentum" in json.loads(result.stdout)


# Real, committed strategy families that tests must never delete on cleanup.
_PERMANENT_FAMILIES = {"momentum", "fundamentals"}


@pytest.fixture()
def _cleanup_scaffolded():
    """Remove strategy files created in the package tree during tests — AND the family package dir
    the file created, if the test introduced it. `strategy new` scaffolds into the real
    `algua/strategies/<family>/` tree, so a test using a throwaway `--family` (e.g. `mom`,
    `new-family`) would otherwise leave an empty `<family>/__init__.py` behind and pollute the
    source tree. A family that still holds a strategy module after the unlink (or a permanent
    family) is left intact."""
    created: list[Path] = []
    yield created
    for p in created:
        p.unlink(missing_ok=True)
        fam = p.parent
        if (
            fam.name not in _PERMANENT_FAMILIES
            and fam.parent.name == "strategies"
            and not any(f.name != "__init__.py" for f in fam.glob("*.py"))
        ):
            import shutil

            shutil.rmtree(fam, ignore_errors=True)


def test_strategy_new_requires_family(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["strategy", "new", "needs_family"])
    assert result.exit_code == 1, result.stdout
    payload = json.loads(result.stdout)
    assert payload["ok"] is False
    assert "family is required" in payload["error"].lower()


def test_strategy_new_hyphen_family_maps_to_underscore_dir(
    tmp_path, monkeypatch, _cleanup_scaffolded
):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["strategy", "new", "hyx", "--family", "mean-reversion"])
    assert result.exit_code == 0, result.stdout
    p = Path(json.loads(result.stdout)["path"])
    _cleanup_scaffolded.append(p)
    assert p.parent.name == "mean_reversion"  # dir uses underscores


def test_strategy_new_scaffolds_loadable_module(tmp_path, monkeypatch, _cleanup_scaffolded):
    # CWD does NOT matter — path must be package-relative, not CWD-relative (#74)
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["strategy", "new", "my_strat", "--family", "momentum"])
    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    # The returned path should be absolute and point inside the installed package,
    # not relative to the test's temporary working directory.
    p = Path(payload["path"])
    _cleanup_scaffolded.append(p)
    assert p.is_absolute(), f"expected absolute path, got {p}"
    assert p.exists(), f"scaffold file not created: {p}"
    # Provenance marker the author-a-strategy contract mandates is emitted by the scaffold.
    assert 'GENERATED_BY = "agent"' in p.read_text()


def test_strategy_new_path_is_package_relative(tmp_path, monkeypatch, _cleanup_scaffolded):
    """Path must resolve to the package strategies/momentum dir regardless of CWD (#74)."""
    monkeypatch.chdir(tmp_path)  # CWD is a temp dir, NOT the project root
    result = runner.invoke(app, ["strategy", "new", "cwd_test_strat", "--family", "momentum"])
    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    p = Path(payload["path"])
    _cleanup_scaffolded.append(p)
    # Must be absolute and NOT inside tmp_path
    assert p.is_absolute()
    assert not str(p).startswith(str(tmp_path)), (
        f"path {p} is inside tmp_path {tmp_path} — still CWD-relative"
    )
    # Must be inside the algua.strategies.momentum package dir
    expected_dir = Path(algua.strategies.__file__).parent / "momentum"
    assert str(p).startswith(str(expected_dir)), (
        f"path {p} is not under strategies/momentum {expected_dir}"
    )


def test_strategy_new_rejects_underscore_name(tmp_path, monkeypatch):
    """`_`-prefixed names are loader-reserved (private/temp), so authoring one would register a
    strategy the loader can never discover. `strategy new` must reject it up front."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ALGUA_KNOWLEDGE_DIR", str(tmp_path / "vault"))
    monkeypatch.setenv("ALGUA_DB_PATH", str(tmp_path / "r.db"))
    result = runner.invoke(app, ["strategy", "new", "_priv", "--family", "momentum"])
    assert result.exit_code == 1, result.stdout
    assert json.loads(result.stdout)["ok"] is False


def test_strategy_new_rejects_unsafe_names(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for bad in ["../evil", "bad-name", "with space", "1abc", "class"]:
        # Pass a valid --family so the failure is unambiguously the bad NAME, not a missing family.
        result = runner.invoke(app, ["strategy", "new", bad, "--family", "momentum"])
        assert result.exit_code == 1, (bad, result.stdout)
        assert json.loads(result.stdout)["ok"] is False


def test_strategy_new_writes_no_vault_doc_and_doc_exports_it(
    tmp_path, monkeypatch, _cleanup_scaffolded,
):
    """`strategy new` registers only; `strategy doc` is the optional Obsidian export."""
    from algua.knowledge.frontmatter import parse_doc

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ALGUA_KNOWLEDGE_DIR", str(tmp_path / "vault"))
    monkeypatch.setenv("ALGUA_DB_PATH", str(tmp_path / "r.db"))
    runner.invoke(app, ["registry", "add", "seed"])
    result = runner.invoke(
        app, ["strategy", "new", "kb_new_strat", "--family", "momentum", "--derived-from", "seed",
              "--author", "human", "--tag", "carry"])
    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    _cleanup_scaffolded.append(Path(payload["path"]))
    assert "doc" not in payload
    assert not (tmp_path / "vault").exists()

    exported = runner.invoke(app, ["strategy", "doc", "kb_new_strat"])
    assert exported.exit_code == 0, exported.stdout
    doc = tmp_path / "vault" / "strategies" / "kb_new_strat.md"
    assert (tmp_path / "vault" / "strategies" / "families" / "momentum.md").exists()
    fm, _ = parse_doc(doc.read_text())
    assert fm["family"] == "[[momentum]]" and fm["derived_from"] == "[[seed]]"
    assert fm["author"] == "human" and fm["tags"] == ["carry"]
    assert fm["hypothesis_status"] == "untested" and fm["stage"] == "idea"


def test_strategy_new_rejects_unsafe_family(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ALGUA_KNOWLEDGE_DIR", str(tmp_path / "vault"))
    result = runner.invoke(app, ["strategy", "new", "alpha", "--family", "../evil"])
    assert result.exit_code == 1, result.stdout
    assert json.loads(result.stdout)["ok"] is False


def test_strategy_doc_syncs_and_builds_index(tmp_path, monkeypatch, _cleanup_scaffolded):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ALGUA_KNOWLEDGE_DIR", str(tmp_path / "vault"))
    monkeypatch.setenv("ALGUA_DB_PATH", str(tmp_path / "r.db"))

    new_result = runner.invoke(app, ["strategy", "new", "kb_sync_strat", "--family", "momentum"])
    assert new_result.exit_code == 0, new_result.stdout
    _cleanup_scaffolded.append(Path(json.loads(new_result.stdout)["path"]))
    # strategy new now registers; no separate registry add needed
    assert runner.invoke(
        app, ["registry", "transition", "kb_sync_strat", "--to", "backtested",
              "--actor", "agent", "--reason", "x"]
    ).exit_code == 0

    result = runner.invoke(app, ["strategy", "doc", "--all"])
    assert result.exit_code == 0, result.stdout
    assert json.loads(result.stdout)["ok"] is True
    # _index.md is now a router; the clickable roster lives in the per-axis pages.
    assert "[[kb_sync_strat]]" in (
        tmp_path / "vault" / "strategies" / "_by-stage.md"
    ).read_text()
    index = (tmp_path / "vault" / "strategies" / "_index.md").read_text()
    assert "[[_by-stage]]" in index and "[[_families]]" in index
    assert "stage: backtested" in (
        tmp_path / "vault" / "strategies" / "kb_sync_strat.md"
    ).read_text()


def test_strategy_doc_missing_doc_errors(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ALGUA_KNOWLEDGE_DIR", str(tmp_path / "vault"))
    monkeypatch.setenv("ALGUA_DB_PATH", str(tmp_path / "r.db"))
    result = runner.invoke(app, ["strategy", "doc", "ghost"])
    assert result.exit_code == 1, result.stdout
    assert json.loads(result.stdout)["ok"] is False


def test_strategy_doc_single_refreshes_family_roster(tmp_path, monkeypatch, _cleanup_scaffolded):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ALGUA_KNOWLEDGE_DIR", str(tmp_path / "vault"))
    monkeypatch.setenv("ALGUA_DB_PATH", str(tmp_path / "r.db"))

    new_result = runner.invoke(app, ["strategy", "new", "kb_fam_strat", "--family", "mom"])
    assert new_result.exit_code == 0, new_result.stdout
    _cleanup_scaffolded.append(Path(json.loads(new_result.stdout)["path"]))
    assert runner.invoke(
        app, ["registry", "transition", "kb_fam_strat", "--to", "backtested",
              "--actor", "agent", "--reason", "x"]
    ).exit_code == 0

    # A single-strategy sync (not --all) must still refresh that strategy's family roster.
    result = runner.invoke(app, ["strategy", "doc", "kb_fam_strat"])
    assert result.exit_code == 0, result.stdout
    assert json.loads(result.stdout)["families"] == ["mom"]
    roster = (tmp_path / "vault" / "strategies" / "families" / "mom.md").read_text()
    assert "### backtested (1)" in roster and "[[kb_fam_strat]]" in roster


# ---------------------------------------------------------------------------
# Task 14: strategy new registers with preflight + rollback
# ---------------------------------------------------------------------------


def test_strategy_new_registers(tmp_path, monkeypatch, _cleanup_scaffolded):
    """strategy new must insert a registry row and expose the metadata via registry show."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ALGUA_KNOWLEDGE_DIR", str(tmp_path / "vault"))
    monkeypatch.setenv("ALGUA_DB_PATH", str(tmp_path / "r.db"))
    out = json.loads(runner.invoke(app, [
        "strategy", "new", "newstrat", "--family", "mean-reversion",
        "--hypothesis-status", "untested",
    ]).stdout)
    assert out["ok"] is True, out
    _cleanup_scaffolded.append(Path(out["path"]))
    rec = json.loads(runner.invoke(app, ["registry", "show", "newstrat"]).stdout)
    assert rec["family"] == "mean-reversion"
    assert rec["stage"] == "idea"


def test_strategy_new_preflight_rejects_existing_registration(tmp_path, monkeypatch):
    """strategy new must fail if a strategy with the same name is already registered."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ALGUA_KNOWLEDGE_DIR", str(tmp_path / "vault"))
    monkeypatch.setenv("ALGUA_DB_PATH", str(tmp_path / "r.db"))
    # Register the name first via registry add.
    runner.invoke(app, ["registry", "add", "dup"])
    # Pass a valid --family so the failure is unambiguously the existing registration.
    result = runner.invoke(app, ["strategy", "new", "dup", "--family", "momentum"])
    out = json.loads(result.stdout)
    assert out["ok"] is False
    assert result.exit_code == 1


def test_strategy_new_rollback_on_scaffold_failure(tmp_path, monkeypatch):
    """If the module scaffold fails after registry insert, the registry row is rolled back."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ALGUA_KNOWLEDGE_DIR", str(tmp_path / "vault"))
    monkeypatch.setenv("ALGUA_DB_PATH", str(tmp_path / "r.db"))

    import algua.cli.strategy_cmd as sc
    import algua.strategies  # noqa: PLC0415

    class _Boom:
        def format(self, **_kwargs):
            raise OSError("disk full")

    monkeypatch.setattr(sc, "_TEMPLATE", _Boom())
    result = runner.invoke(app, ["strategy", "new", "rollbackme", "--family", "momentum"])
    assert json.loads(result.stdout)["ok"] is False
    # The registry row must have been removed by the rollback.
    listed = json.loads(runner.invoke(app, ["registry", "list"]).stdout)
    assert "rollbackme" not in [r["name"] for r in listed]
    # The module .py file must also have been cleaned up by the rollback.
    module_path = Path(algua.strategies.__file__).parent / "momentum" / "rollbackme.py"
    assert not module_path.exists(), f"rollback left behind module file: {module_path}"
