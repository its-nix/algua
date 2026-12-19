"""The funnel's commands on one idea, each in its own jail.

An idea's code was written by a model. The jail has no network and starts empty: it gets the
system's programs, this package, and what the command needs. ``check`` gets the idea's file only;
the others also the research panel (read-only) and the ledger. Sign-ins, the raw price files with
the sealed years, and everything else on the host do not exist inside it.

Known limit: an idea's code runs in the process that scores it, records it in the ledger and prints
the answer, so code made to cheat could forge all three; a secret mark on the answer would sit in
that same process. So no pass counts by itself: the judge takes only code that someone has read and
approved, and scores it again in its own process. And no text of an answer on real prices goes on to
writers or the sheet: ``_known`` lets numbers and our own words through, nothing else.
"""

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from algua.funnel.fixes import BLOCKS, NAMES
from algua.funnel.ledger import Refused

SECONDS = 1800
ROOT = Path(__file__).resolve().parents[2]
SYSTEM = ("/usr", "/etc/passwd", "/etc/localtime", "/etc/ld.so.cache")
WORDS = frozenset((*NAMES, *BLOCKS, *"""
passed checks link trades gross_t net_t net_r profit_before_costs trades_enough beats_random_timing
t double_cost_t without_best_days_r late_t runs t_at_bar nearby_settings_profit no_single_quarter
three_of_four_blocks calm_profit wild_profit profit_without_best_market link_holds_later
payoff_at_least_2r beats_coin_flip_direction late_entry_profit double_cost_profit
cost_per_trade_under_0_1r double_cost_r cost_per_trade_r coin_flip_p95_r late_1_r late_5_r late_15_r
kept tries_left menu hours day trend ended wild calm with against flat losing gross_r target stop
time_exit force_flat expired cutoff early_t helps_early helps_late per_trade mean_r detectable_r
win_rate avg_win_r avg_loss_r payoff under_2r path worst_day_r max_drawdown_r longest_losing_streak
""".split()))


def _known(x: Any) -> Any:
    """``x`` with only our own words and plain numbers left in it; of a list, only words. The idea
    can forge ``x``, so no form of it may raise."""
    if isinstance(x, dict):
        return {k: _known(v) for k, v in x.items() if k in WORDS}
    if isinstance(x, list):
        return [w for w in x if isinstance(w, str) and w in WORDS]
    return round(x, 3) if isinstance(x, float) else x if isinstance(x, int) or x in WORDS else None


def _pythons(link: Path) -> list[str]:
    """The folders of the environment's Python when uv brought its own: the one its link names,
    which may be uv's short name for it, and the real one."""
    homes = [Path(sys.base_prefix).resolve()]
    for _ in range(40):  # as many links as Linux itself follows
        if not link.is_symlink():
            break
        link = Path(os.path.normpath(link.parent / os.readlink(link)))
        homes.append(link.parents[1])
    homes.append(link.resolve().parents[1])
    return list(dict.fromkeys(str(h) for h in homes if not h.is_relative_to("/usr")))


@dataclass(frozen=True)
class JailedFunnel:
    panel: Path
    ledger: Path
    algua: Path = Path(sys.executable).with_name("algua")

    def command(self, *args: str) -> list[str]:
        bwrap = shutil.which("bwrap")
        if bwrap is None:
            raise RuntimeError("the jail needs bwrap: run this on the server")
        seen = [*SYSTEM, *_pythons(self.algua.with_name("python")), str(ROOT / "algua"),
                str(self.algua.parents[1])]
        if args[0] in ("check", "test"):
            seen.append(args[1])  # the idea's file
        if args[0] != "check":
            seen.append(str(self.panel))
        if args[0] == "eda" and (ROOT / "docs" / "brand").is_dir():
            seen.append(str(ROOT / "docs" / "brand"))  # the page's font and wordmark
        binds = [x for path in seen for x in ("--ro-bind", path, path)]
        if args[0] == "eda":  # it only reads the ledger; it writes its pages to ``--out``, last
            binds += ["--ro-bind", str(self.ledger.parent), str(self.ledger.parent),
                      "--bind", args[-1], args[-1]]
        elif args[0] != "check":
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
            ours = "bwrap: " in done.stderr or "Traceback" in done.stderr
            if args[0] == "check" and done.returncode and not ours:
                return {"ok": False, "error": f"it ended the process (exit {done.returncode})"}
            raise RuntimeError(f"funnel {args[0]}: exit {done.returncode}: "
                               f"{done.stderr[-500:]}") from None
        if answer.get("code") == "idea_refused":
            raise Refused(answer["error"])
        if done.returncode and args[0] != "check":
            raise RuntimeError(f"funnel {args[0]}: {answer.get('error')}")
        if args[0] == "check":  # on invented prices it may speak
            return answer
        return _known(answer) | ({"error": "its rule breaks"} if "error" in answer else {})

    def check(self, file: Path) -> dict[str, Any]:
        return self._run("check", str(file))

    def test(self, file: Path, link: bool, theme: str) -> dict[str, Any]:
        return self._run("test", str(file), *(["--link"] if link else []), "--from", theme)

    def losses(self, name: str) -> dict[str, Any]:
        return self._run("losses", name)

    def fix(self, name: str, fix: str) -> dict[str, Any]:
        return self._run("fix", name, fix)

    def screen(self, name: str) -> dict[str, Any]:
        return self._run("screen", name)

    def eda(self, name: str, out: Path, *window: str) -> None:
        """Write the idea's EDA views to ``out``, a folder of its own; its answer is not needed.
        ``window``: the ``--start`` and ``--end`` options, if any."""
        out.mkdir(parents=True, exist_ok=True)
        self._run("eda", name, "--here", *window, "--out", str(out.resolve()))


def models(variable: str) -> list[str]:
    found = os.environ.get(variable, "").split()
    if not found:
        raise ValueError(f"set {variable} to one or more provider/model names")
    return found
