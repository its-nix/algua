"""The funnel's commands on one idea, each in its own jail.

An idea's code was written by a model. The jail has no network, sees the host read-only, and of the
data folders only the research panel and the ledger; sign-in files are hidden too. The raw price
files, which include the sealed years, do not exist inside it.
"""

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SECONDS = 1800
HIDE = (".config", ".ssh", ".local/share/opencode", "algua-data")  # under the home folder


@dataclass(frozen=True)
class JailedFunnel:
    panel: Path
    ledger: Path
    home: Path  # the folder of ``work``: the idea files
    algua: Path = Path(sys.executable).with_name("algua")

    def command(self, *args: str) -> list[str]:
        bwrap = shutil.which("bwrap")
        if bwrap is None:
            raise RuntimeError("the jail needs bwrap: run this on the server")
        user = Path.home()
        hidden = [x for h in HIDE if (user / h).is_dir() for x in ("--tmpfs", str(user / h))]
        for p in (self.panel, self.home):
            hidden += ["--ro-bind", str(p), str(p)]
        hidden += ["--bind", str(self.ledger.parent), str(self.ledger.parent)]
        return [bwrap, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
                *hidden, "--unshare-net", "--unshare-pid", "--new-session", "--die-with-parent",
                "--clearenv", "--setenv", "HOME", str(user), "--setenv", "PATH", "/usr/bin:/bin",
                "--setenv", "ALGUA_FUNNEL_PANEL", str(self.panel),
                "--setenv", "ALGUA_FUNNEL_LEDGER", str(self.ledger),
                str(self.algua), "funnel", *args]

    def _run(self, *args: str) -> dict[str, Any]:
        try:
            done = subprocess.run(self.command(*args), capture_output=True, text=True,
                                  timeout=SECONDS, cwd="/")
        except subprocess.TimeoutExpired:
            return {"ok": False, "passed": False, "error": f"ran longer than {SECONDS} seconds"}
        try:
            # The idea could print too; the command's own answer is the last JSON document.
            answer = json.loads(done.stdout[done.stdout.rindex("\n{") + 1 :]
                                if "\n{" in done.stdout else done.stdout)
        except ValueError:
            raise RuntimeError(f"funnel {args[0]}: exit {done.returncode}: "
                               f"{done.stderr[-500:]}") from None
        if done.returncode and args[0] != "check":
            raise RuntimeError(f"funnel {args[0]}: {answer.get('error')}")
        return answer

    def check(self, file: Path) -> dict[str, Any]:
        return self._run("check", str(file))

    def test(self, file: Path, link: bool) -> dict[str, Any]:
        return self._run("test", str(file), *(["--link"] if link else []))

    def losses(self, name: str) -> dict[str, Any]:
        return self._run("losses", name)

    def fix(self, name: str, fix: str) -> dict[str, Any]:
        return self._run("fix", name, fix)

    def screen(self, name: str) -> dict[str, Any]:
        return self._run("screen", name)


def models(variable: str) -> Sequence[str]:
    found = os.environ.get(variable, "").split()
    if not found:
        raise ValueError(f"set {variable} to one or more provider/model names")
    return found
