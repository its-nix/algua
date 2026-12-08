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
