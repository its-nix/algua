import json
import subprocess
import sys

import pytest


@pytest.mark.parametrize(
    ("flags", "code"),
    [
        (
            ["--case", "P08", "--side", "short", "--variant", "missing-history", "--include-trace"],
            0,
        ),
        (["--case", "P99"], 2),
        (["--variant", "nonexistent"], 2),
    ],
)
def test_offline_command(flags, code):
    run = subprocess.run(
        [sys.executable, "-m", "scripts.ibkr_probe", *flags], capture_output=True, text=True
    )
    assert run.returncode == code, run.stdout
    output = json.loads(run.stdout)
    assert output["source"] == "simulated"
    if code == 0:
        assert output["harness"] == "pass" and output["paper_capture"] == "unrun"
        (result,) = output["results"]
        assert result["verdict"] == "inconclusive" and result["slot_occupied"]
        assert result["trace"]["source"] == "simulated"
