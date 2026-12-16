"""The funnel's commands on one idea, each in its own jail.

An idea's code was written by a model. The jail has no network and starts empty: it gets the
system's programs, this package, and what the command needs. ``check`` gets the idea's file only;
the others also the research panel (read-only) and the ledger. Sign-ins, the raw price files with
the sealed years, and everything else on the host do not exist inside it.

Known limit: an idea's code runs in the process that scores it, records it in the ledger and prints
the answer, so code made to cheat could forge all three; a secret mark on the answer would sit in
that same process. So no pass counts by itself: the judge takes only code that someone has read and
approved, and scores it again in its own process.
"""

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from algua.funnel.ledger import Refused

SECONDS = 1800
ROOT = Path(__file__).resolve().parents[2]
SYSTEM = ("/usr", "/etc/passwd", "/etc/localtime", "/etc/ld.so.cache")


@dataclass(frozen=True)
class JailedFunnel:
    panel: Path
    ledger: Path
    algua: Path = Path(sys.executable).with_name("algua")

    def command(self, *args: str) -> list[str]:
        bwrap = shutil.which("bwrap")
        if bwrap is None:
            raise RuntimeError("the jail needs bwrap: run this on the server")
        python = Path(sys.base_prefix).resolve()  # outside /usr when uv brought its own
        seen = [*SYSTEM, *([str(python)] if not python.is_relative_to("/usr") else []),
                str(ROOT / "algua"), str(self.algua.parents[1])]
        if args[0] in ("check", "test"):
            seen.append(args[1])  # the idea's file
        if args[0] != "check":
            seen.append(str(self.panel))
        binds = [x for path in seen for x in ("--ro-bind", path, path)]
        if args[0] != "check":
            binds += ["--bind", str(self.ledger.parent), str(self.ledger.parent)]
        return [bwrap, "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
                *(x for d in ("bin", "lib", "lib64") for x in ("--symlink", f"usr/{d}", f"/{d}")),
                *binds, "--unshare-net", "--unshare-pid", "--new-session", "--die-with-parent",
                "--clearenv", "--setenv", "HOME", "/tmp", "--setenv", "PATH", "/usr/bin:/bin",
                "--setenv", "ALGUA_FUNNEL_PANEL", str(self.panel),
                "--setenv", "ALGUA_FUNNEL_LEDGER", str(self.ledger),
                str(self.algua), "funnel", *args]

    def _run(self, *args: str) -> dict[str, Any]:
        try:
            done = subprocess.run(self.command(*args), capture_output=True, text=True,
                                  timeout=SECONDS, cwd="/")
        except subprocess.TimeoutExpired:
            if args[0] == "check":
                return {"ok": False, "error": f"ran longer than {SECONDS} seconds"}
            raise RuntimeError(f"funnel {args[0]}: ran longer than {SECONDS} seconds") from None
        try:
            # The idea could print too, even without a line end. The command's own answer is the
            # last JSON document; inside it, only the outermost keys are indented by two.
            at = max(done.stdout.rfind("\n{") + 1, done.stdout.rfind('{\n  "'))
            answer = json.loads(done.stdout[at:])
        except ValueError:
            raise RuntimeError(f"funnel {args[0]}: exit {done.returncode}: "
                               f"{done.stderr[-500:]}") from None
        if answer.get("code") == "idea_refused":
            raise Refused(answer["error"])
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


def models(variable: str) -> list[str]:
    found = os.environ.get(variable, "").split()
    if not found:
        raise ValueError(f"set {variable} to one or more provider/model names")
    return found
