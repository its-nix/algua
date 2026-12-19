"""``algua funnel eda``: one idea's page from the ledger and its frozen source, or a batch's page.

An idea's code was written by a model, so by default each idea runs in the funnel's jail
(``JailedFunnel.eda``), which may write only to a scratch folder of its own. Its views
(``<idea>.json``) were written next to that code, so outside the jail they are read as plain
numbers and short plain words only (``_clean``), and its page is drawn here from them and the
ledger: nothing the idea's code wrote reaches the owner's browser as markup. ``here`` runs the code
in this process instead, as the jail itself does. The panel is loaded only up to the validation
year.
"""

import json
import os
import re
import shutil
from collections import Counter
from collections.abc import Callable
from datetime import date
from math import isfinite
from pathlib import Path
from typing import Any

from algua.funnel import steps
from algua.funnel.eda import FLAGS, views, window
from algua.funnel.eda_page import batch_page, idea_page
from algua.funnel.fixes import refine
from algua.funnel.flow import Idea
from algua.funnel.jail import JailedFunnel
from algua.funnel.ledger import Attempt, Ledger, ledger_path
from algua.funnel.panel import Panel
from algua.funnel.score import TWO_R, Score, Scorer
from algua.markets.specs import VALIDATION_START
from algua.primitives.atomic_io import write_text_atomic

NAME = re.compile(r"[a-z][a-z0-9_]{2,60}")  # as ``flow.Idea.load`` takes them
PLAIN = re.compile(r"[A-Za-z0-9_.:+\- ]{0,64}")  # every word the views hold
MAX_VIEWS = 20_000_000  # bytes of one idea's views


def home() -> Path:
    """``$ALGUA_DATA_DIR/funnel/eda``, or ``~/algua-data/funnel/eda``: never the repo."""
    return Path(os.environ.get("ALGUA_DATA_DIR") or Path.home() / "algua-data") / "funnel" / "eda"


def recorded(ledger: Ledger, name: str) -> dict[str, Any]:
    """The idea's fixes, its last verdict and the nearby settings the screen scored."""
    done = ledger.attempts(name)
    screen = next((a for a in done if a.step == "screen"), None)
    test = next((a for a in done if a.step == "test"), None)
    kept = [a for a in done if a.step == "fix" and a.result.get("kept")]
    fixes = screen.fixes if screen else kept[-1].fixes if kept else ()
    last: Attempt | None = screen or test
    verdict = None if last is None else {
        "step": "screen" if last is screen else "first test",
        "passed": bool(last.result.get("passed")),
        "checks": last.result.get("checks") or {"runs": False}}
    return {"fixes": list(fixes), "verdict": verdict,
            "nearby": [(a.params, a.result) for a in done if a.step == "nearby"]}


def under_2r(score: Score) -> int:
    """Trades that aim under 2R: only an idea from before the rule (funnel-3) has any."""
    return sum(t.target < TWO_R * t.stop for _, t, _ in score.fills)


def one(scorer: Scorer, ledger: Ledger, name: str, out: Path, span: tuple[date, date]
        ) -> dict[str, Any]:
    """Score one idea over ``span`` and write ``<idea>.html`` and ``<idea>.json``."""
    span = window(*span)
    idea, rec = Idea.load(name, ledger.source(name)), recorded(ledger, name)
    # The page decides nothing, so it also replays ideas written before the 2R rule (funnel-3);
    # it flags their trades under 2R instead of stopping.
    score = scorer.score(refine(idea.rule, rec["fixes"], idea.signal, two_r=False), idea.params,
                         idea.markets, *span, two_r=False)
    # The screen scored the nearby settings on the whole training years: no other window compares.
    whole = span == steps.TRAINING
    v = views(scorer, score, idea.params, rec["nearby"] if whole else ())
    v["headline"]["trades_under_2r"] = under = under_2r(score)
    v["flags"] += ["under_2r_design"] if under else []
    v["nearby"]["whole_training"] = whole
    return _write(out, {"idea": name, "window": [d.isoformat() for d in span],
                        "markets": list(idea.markets), "params": idea.params,
                        "fixes": rec["fixes"], "verdict": rec["verdict"]}, v)


def _clean(x: Any, depth: int = 0) -> Any:
    """``x`` if it is plain JSON of finite numbers and short plain words; ValueError otherwise."""
    if depth > 6:
        raise ValueError("the views nest too deep")
    if x is None or isinstance(x, bool | int):
        return x
    if isinstance(x, float):
        return x if isfinite(x) else None
    if isinstance(x, str) and PLAIN.fullmatch(x):
        return x
    if isinstance(x, list):
        return [_clean(v, depth + 1) for v in x]
    if isinstance(x, dict):
        return {_clean(k, depth + 1): _clean(v, depth + 1) for k, v in x.items()}
    raise ValueError("the views hold something other than numbers and plain words")


def publish(ledger: Ledger, name: str, made: Path, out: Path, span: tuple[date, date]
            ) -> dict[str, Any]:
    """The page of the views the jail wrote to ``made``, drawn outside it into ``out``."""
    path = made / f"{name}.json"
    if path.stat().st_size > MAX_VIEWS:
        raise ValueError(f"{name}: its views are too large")
    got = _clean(json.loads(path.read_text()))
    rec = recorded(ledger, name)
    return _write(out, {"idea": name, "window": [d.isoformat() for d in span],
                        "markets": list(got["about"]["markets"]),
                        "params": dict(got["about"]["params"]), "fixes": rec["fixes"],
                        "verdict": rec["verdict"]},
                  {**got["views"], "flags": [k for k in got["views"]["flags"] if k in FLAGS]})


def _write(out: Path, about: dict[str, Any], v: dict[str, Any]) -> dict[str, Any]:
    name = about["idea"]
    out.mkdir(parents=True, exist_ok=True)
    write_text_atomic(idea_page(about, v), out / f"{name}.html")
    write_text_atomic(json.dumps({"about": about, "views": v}), out / f"{name}.json")
    return {"idea": name, "page": str(out / f"{name}.html"), "views": str(out / f"{name}.json"),
            "trades": v["headline"]["trades"], "r_per_trade": v["headline"]["mean_r"],
            "flags": v["flags"]}


def _num(x: Any) -> float | None:
    return float(x) if isinstance(x, int | float) and isfinite(x) else None


def _summary(path: Path) -> dict[str, Any]:
    """The few numbers the batch page shows, read defensively from one idea's views."""
    try:
        v = json.loads(path.read_text())["views"]
        head, side = v["headline"], {g["part"]: g for g in v["by_side"]}
        gains = [g["r_total"] for g in v["by_hour"] if (_num(g["r_total"]) or 0) > 0]
        return {"trades": int(head["trades"]), "mean_r": _num(head["mean_r"]),
                "payoff": _num(head["payoff"]), "win_rate": _num(head["win_rate"]),
                "cost_r_per_trade": _num(head["cost_r_per_trade"]),
                "long_r_per_trade": _num(side["long"]["r_per_trade"]),
                "short_r_per_trade": _num(side["short"]["r_per_trade"]),
                "best_hour_share": max(gains) / sum(gains) if gains else None,
                "flags": [k for k in v["flags"] if k in FLAGS]}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def batch(ledger: Ledger, out: Path, run: Callable[[str], Any]) -> dict[str, Any]:
    """Every idea's page through ``run``, then ``index.html`` across them."""
    names = list(dict.fromkeys(a.idea for a in ledger.attempts()))
    out.mkdir(parents=True, exist_ok=True)
    rows, broke = [], []
    for name in names:
        for old in (f"{name}.json", f"{name}.html"):  # never an older run's numbers
            (out / old).unlink(missing_ok=True)
        try:
            run(name)
        except Exception as exc:  # noqa: BLE001 - one idea's failure must not end the batch
            broke.append({"idea": name, "error": type(exc).__name__})
        rec = recorded(ledger, name)
        verdict = rec["verdict"] or {"step": "none", "passed": False, "checks": {}}
        stage = f"{verdict['step']} ({'passed' if verdict['passed'] else 'failed'})"
        rows.append({"idea": name, "stage": stage, "passed": verdict["passed"],
                     "screened": verdict["step"] == "screen",
                     "failed": [k for k, ok in verdict["checks"].items() if not ok],
                     "page": (out / f"{name}.html").exists() and (out / f"{name}.json").exists(),
                     **{"trades": 0, "mean_r": None, "payoff": None, "win_rate": None,
                        "cost_r_per_trade": None, "long_r_per_trade": None,
                        "short_r_per_trade": None, "best_hour_share": None, "flags": []},
                     **_summary(out / f"{name}.json")})
    rows.sort(key=lambda r: 1e9 if r["mean_r"] is None else -r["mean_r"])  # no numbers last
    failed = dict(Counter(k for r in rows for k in r["failed"]))
    flagged = dict(Counter(k for r in rows for k in r["flags"]))
    counts = {"ideas": len(rows),
              "passed_first_test": sum(r["passed"] or r["screened"] for r in rows),
              "screened": sum(r["screened"] for r in rows),
              "passed_screen": sum(r["screened"] and r["passed"] for r in rows)}
    made = f"Training years to {VALIDATION_START} · {len(rows)} ideas in the funnel's ledger"
    write_text_atomic(batch_page(counts, rows, failed, flagged, made), out / "index.html")
    return {**counts, "page": str(out / "index.html"), "failed_checks": failed,
            "patterns": flagged, "broke": broke}


def command(idea: str | None, every: bool, out: Path | None, dates: tuple[str | None, str | None],
            here: bool, panel: Path) -> dict[str, Any]:
    """What the CLI prints: one idea's page, or ``every`` idea's and the batch page."""
    if every == (idea is not None):
        raise ValueError("give one idea or --batch")
    span = window(*(date.fromisoformat(x) if x else None for x in dates))
    folder, ledger = (out or home()).resolve(), Ledger(ledger_path())
    options = [x for flag, d in zip(("--start", "--end"), dates, strict=True) if d
               for x in (flag, d)]
    scorer: list[Scorer] = []  # loaded once, on first use

    def run(name: str) -> dict[str, Any]:
        if not NAME.fullmatch(name):  # before it names a file or a folder to clear
            raise ValueError("an idea's name is 3 to 61 of a-z, 0-9 and _, from a letter")
        ledger.source(name)  # a tested idea, or ValueError
        if not here:
            made = folder / ".jail" / name
            shutil.rmtree(made, ignore_errors=True)
            made.mkdir(parents=True)
            try:
                JailedFunnel(panel, ledger_path()).eda(name, made, *options)
                return publish(ledger, name, made, folder, span)
            finally:
                shutil.rmtree(made, ignore_errors=True)
        if not scorer:
            scorer.append(Scorer(Panel.load(panel, VALIDATION_START)))
        return one(scorer[0], ledger, name, folder, span)

    return batch(ledger, folder, run) if every else run(str(idea))
