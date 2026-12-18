"""``algua funnel eda``: one idea's page from the ledger and its frozen source, or a batch's page.

An idea's code was written by a model, so by default each idea runs in the funnel's jail
(``JailedFunnel.eda``), which writes its page and its views (``<idea>.json``) to the output folder;
``here`` runs it in this process instead, as the jail itself does. The batch page is built outside
the jail from the ledger (trusted) and those JSON files (written next to idea code, so only their
numbers and known flag names are read). The panel is loaded only up to the validation year.
"""

import json
import os
from collections.abc import Callable
from datetime import date
from math import isfinite
from pathlib import Path
from typing import Any

from algua.funnel.eda import FLAGS, views, window
from algua.funnel.eda_page import batch_page, idea_page
from algua.funnel.fixes import refine
from algua.funnel.flow import Idea
from algua.funnel.jail import JailedFunnel
from algua.funnel.ledger import Attempt, Ledger, ledger_path
from algua.funnel.panel import Panel
from algua.funnel.score import Scorer
from algua.markets.specs import VALIDATION_START
from algua.primitives.atomic_io import write_text_atomic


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


def one(scorer: Scorer, ledger: Ledger, name: str, out: Path, span: tuple[date, date]
        ) -> dict[str, Any]:
    """Score one idea over ``span`` and write ``<idea>.html`` and ``<idea>.json``."""
    span = window(*span)
    idea, rec = Idea.load(name, ledger.source(name)), recorded(ledger, name)
    score = scorer.score(refine(idea.rule, rec["fixes"], idea.signal), idea.params, idea.markets,
                         *span)
    v = views(scorer, score, idea.params, rec["nearby"])
    about = {"idea": name, "window": [d.isoformat() for d in span],
             "markets": list(idea.markets), "params": idea.params, "fixes": rec["fixes"],
             "verdict": rec["verdict"]}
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
        (out / f"{name}.json").unlink(missing_ok=True)  # never an older run's numbers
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
    rows.sort(key=lambda r: -1e9 if r["mean_r"] is None else -r["mean_r"])
    failed: dict[str, int] = {}
    flagged: dict[str, int] = {}
    for r in rows:
        for k in r["failed"]:
            failed[k] = failed.get(k, 0) + 1
        for k in r["flags"]:
            flagged[k] = flagged.get(k, 0) + 1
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
        if not here:
            JailedFunnel(panel, ledger_path()).eda(name, folder, *options)
            return {"idea": name, "page": str(folder / f"{name}.html"),
                    "views": str(folder / f"{name}.json")}
        if not scorer:
            scorer.append(Scorer(Panel.load(panel, VALIDATION_START)))
        return one(scorer[0], ledger, name, folder, span)

    return batch(ledger, folder, run) if every else run(str(idea))
