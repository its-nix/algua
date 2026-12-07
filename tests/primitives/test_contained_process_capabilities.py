import errno
import os
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from algua.primitives.contained_process import run_contained


@pytest.mark.parametrize("missing", ["waitid", "P_PID", "WEXITED", "WNOWAIT", "WNOHANG", "killpg"])
def test_missing_capability_refuses_before_popen(
    missing: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Isolate each missing capability even on hosts that lack waitid themselves.
    monkeypatch.setattr(os, "waitid", getattr(os, "waitid", Mock()), raising=False)
    monkeypatch.delattr(os, missing, raising=False)
    launch = Mock(side_effect=AssertionError("launched unsupported child"))
    monkeypatch.setattr(subprocess, "Popen", launch)

    with pytest.raises(OSError) as exc:
        run_contained(["unused"], cwd=tmp_path, env={}, timeout=1, max_stdout=1,
                      stderr_capture=1, grace=0)

    assert exc.value.errno == errno.ENOTSUP
    assert f"os.{missing}" in str(exc.value)
    launch.assert_not_called()
