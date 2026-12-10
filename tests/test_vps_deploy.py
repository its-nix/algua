"""The VPS deploy installs only units that exist in the repo, and its scripts parse."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_managed_units_exist_and_deploy_units_are_managed():
    lines = (ROOT / "deploy/systemd/vps-managed-units").read_text().splitlines()
    units = [u for u in lines if u and not u.startswith("#")]
    assert {"algua-deploy.service", "algua-deploy.timer"} <= set(units)
    for unit in units:
        assert (ROOT / "deploy/systemd" / unit).is_file(), unit


def test_deploy_and_cycle_scripts_parse():
    for script in ("deploy/scripts/algua-deploy.sh", ".opencode/scripts/futures-idea-cycle.sh",
                   "scripts/fetch_video_sources.sh", "scripts/fetch_x_sources.sh",
                   "scripts/fetch_mac_sources.sh"):
        subprocess.run(["bash", "-n", str(ROOT / script)], check=True)


def test_a_deploy_enables_new_timers_but_never_one_an_operator_disabled(tmp_path):
    script = (ROOT / "deploy/scripts/algua-deploy.sh").read_text()
    block = script[script.index("reload=0"):script.index("printf '{\"at\"")]
    repo, units = tmp_path / "repo/deploy/systemd", tmp_path / "units"
    repo.mkdir(parents=True)
    units.mkdir()
    (repo / "vps-managed-units").write_text("new.timer\npaused.timer\n")
    for name in ("new.timer", "paused.timer"):
        (repo / name).write_text("changed")
    (units / "paused.timer").write_text("old")
    stubs = 'log() { :; }\nsystemctl() { echo "$*" >> "$CALLS"; }\n'
    subprocess.run(["bash", "-c", stubs + block], check=False,
                   env={"PATH": "/usr/bin:/bin", "REPO": str(tmp_path / "repo"),
                        "UNITS_DIR": str(units), "CALLS": str(tmp_path / "calls")})
    assert (tmp_path / "calls").read_text().splitlines() == [
        "daemon-reload", "enable --now new.timer"]
    assert (units / "paused.timer").read_text() == "changed"
