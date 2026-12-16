"""Check the funnel's simulator against the old desk engine on every idea already scored.

For each idea file, the old rule's entries at its base setting (train and validation years only) are
played by both simulators: the same entries must be admitted and end with the same outcome, at the
same minute, with the same net R. This file imports the old engine and goes when that goes.

    uv run python scripts/funnel_engine_parity.py --store ~/algua-data/mes-store \
        --panel ~/algua-data/funnel/research-panel --ideas <folder of idea files> --jobs 4
"""

import argparse
import importlib.util
import json
import multiprocessing
from collections import Counter
from pathlib import Path
from typing import Any

from algua.data.store import DataStore
from algua.funnel import engine
from algua.funnel.panel import Panel, index
from algua.futures import cross_market, ideas, vol_search
from algua.futures import screen_v3 as v3
from algua.futures.continuation_real import LONG_SPLIT, load_sessions
from algua.futures.intraday_ideas import exit_problem
from algua.futures.intraday_search import contexts
from algua.futures.overnight_context import load_overnight

OPEN = index(8, 30)
STATE: dict[str, Any] = {}


def _module(path: Path):
    spec = importlib.util.spec_from_file_location(f"parity_{path.stem}", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _new(found, grid, adr: float, converted) -> list[tuple[str, int, float]]:
    """The new engine's admitted trades of one session: outcome, end minute, net R."""
    out, free = [], 0
    for raw in found:
        if raw.stop <= 0 or raw.target <= 0 or exit_problem(raw, 390):
            continue
        at = OPEN + raw.index
        if at + 1 < free:
            continue
        c = vol_search._scaled(raw, converted, lambda v: v3.from_legacy(v, adr))
        leave = None if c.exit_index is None else OPEN + c.exit_index
        trade = engine.Trade(at, c.side, c.stop, c.target, "SP", leave, c.trail, c.breakeven)
        fill = engine.replay(grid, trade)
        free = fill.over
        out.append((fill.outcome, fill.over, engine.net_r(trade, fill)))
    return out


def compare(path: Path) -> dict[str, Any]:
    """One idea. An idea the old engine itself cannot play is an ``error``, not a difference."""
    sessions, ctx, panel, row = (STATE[k] for k in ("sessions", "ctx", "panel", "row"))
    try:
        module = _module(path)
        params = module.META["params"]
        days = [d for d in sorted(sessions) if ctx[d].adr is not None]
        found = {d: module.rule(sessions[d], ctx[d], dict(params)) for d in days}
        return _compare(path.stem, found, sessions, ctx, panel, row)
    except Exception as exc:  # noqa: BLE001 - the old engine recorded these as errors too
        return {"idea": path.stem, "error": f"{type(exc).__name__}: {exc}"[:200]}


def _compare(idea: str, found, sessions, ctx, panel, row) -> dict[str, Any]:
    converted = vol_search.fixed_distances(
        c for d, cs in found.items() if LONG_SPLIT.partition(d) == "train" for c in cs)
    trades, differ, worst, total = 0, 0, 0.0, [0.0, 0.0]
    for d, candidates in found.items():
        if not candidates:
            continue
        bars, adr = sessions[d], ctx[d].adr
        old = [(e.outcome, OPEN + int((e.terminal_at - bars[0].start).total_seconds() // 60), r)
               for _, r, e in vol_search._episodes(candidates, bars, adr, converted)]
        new = _new(candidates, panel.bars["SP"][row[d]], adr, converted)
        trades += len(old)
        total[0] += sum(r for *_, r in old)
        total[1] += sum(r for *_, r in new)
        if [x[:2] for x in old] != [x[:2] for x in new]:
            differ += 1
            continue
        worst = max([worst, *(abs(a[2] - b[2]) for a, b in zip(old, new, strict=True))])
    return {"idea": idea, "trades": trades, "sessions_differ": differ, "worst_r": worst,
            "total_gap": abs(total[0] - total[1])}


def main() -> None:
    ap = argparse.ArgumentParser()
    for name in ("--store", "--panel", "--ideas", "--out"):
        ap.add_argument(name, type=lambda p: Path(p).expanduser(), required=name != "--out")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--only", nargs="*", help="compare only these idea names")
    args = ap.parse_args()
    store = DataStore(args.store)
    sessions, _ = load_sessions(store, LONG_SPLIT)
    overnight = load_overnight(store, sessions, LONG_SPLIT)
    panel = Panel.load(args.panel)
    row = {d: i for i, d in enumerate(panel.days)}
    missing = [d for d in sessions if d not in row]
    if missing:
        raise SystemExit(f"{len(missing)} old sessions are not in the panel, e.g. {missing[:5]}")
    ctx = contexts(sessions, overnight, cross_market.load(args.store, LONG_SPLIT.sealed_start))
    STATE.update(sessions=sessions, ctx=ctx, panel=panel, row=row)
    ideas.__path__.append(str(args.ideas))  # some ideas import a date list from another idea
    files = sorted(p for p in args.ideas.glob("*.py") if p.stem != "__init__")
    if args.only:
        files = [p for p in files if p.stem in args.only]
    with multiprocessing.get_context("fork").Pool(args.jobs) as pool:
        results = list(pool.imap_unordered(compare, files, chunksize=4))
    errors = Counter(r["error"] for r in results if "error" in r)
    done = [r for r in results if "error" not in r]
    if args.out:
        args.out.write_text(json.dumps(results))
    print(json.dumps({
        "ideas": len(files), "compared": len(done), "errors": dict(errors),
        "with_trades": sum(r["trades"] > 0 for r in done),
        "sessions": len(sessions), "trades": sum(r["trades"] for r in done),
        "ideas_that_differ": sum(r["sessions_differ"] > 0 for r in done),
        "sessions_that_differ": sum(r["sessions_differ"] for r in done),
        "worst_r_gap_per_trade": max((r["worst_r"] for r in done), default=None),
        "worst_total_gap": max((r["total_gap"] for r in done), default=None)}))


if __name__ == "__main__":
    main()
