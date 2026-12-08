"""Calibrate the research screen with planted edges of known size (funnel spec §5.1).

An oracle rule trades a fixed share ``f`` of sessions at a seeded random minute between 09:00 and
12:30 CT, with one fixed bracket. It reads the session's future on purpose: it picks the side whose
bracket nets more with probability ``q`` (``q = 0.5`` is the null: no edge). Each run goes through
the unchanged ``evaluate_search`` (simulator, neighbours, random-time control, deletion), and its
raw report and daily net cents are stored in the idea ledger's ``calibrations`` table. Any screen
version can then be applied to every run: the null cells give the per-idea false-pass rate and the
others its power. Runs are never counted as research trials.
"""

import hashlib
import json
from datetime import UTC, datetime
from statistics import mean
from typing import Any

from algua.futures import screen
from algua.futures.continuation_real import LONG_SPLIT as SPLIT
from algua.futures.idea_ledger import _db, trial_count
from algua.futures.intraday_ideas import Candidate, _replay
from algua.futures.intraday_search import SearchRule, evaluate_search
from algua.futures.market import MES_TICK_SIZE

ORACLE_VERSION = "oracle-v1"
TABLE = "calibrations"
BRACKET = {"stop": 20, "target": 20}  # ticks; 1R = 20 ticks = $25 per MES contract
R_USD = BRACKET["stop"] * float(MES_TICK_SIZE) * 5  # MES multiplier $5 per index point
FIRST, SPAN = 30, 210  # decision minute drawn from bars 30..239 (09:00..12:29 CT)


def _u(*parts: object) -> float:
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


def oracle(f: float, q: float, seed: int) -> SearchRule:
    def rule(bars, ctx, p):
        day = bars[0].start.date().isoformat()
        if _u(seed, day, "trade") >= f:
            return []
        i = FIRST + int(_u(seed, day, "minute") * SPAN)
        net = {
            side: _replay(ORACLE_VERSION, bars, Candidate(i, side, p["stop"], p["target"]))
            .net_dollars
            for side in (1, -1)
        }
        best = 1 if net[1] >= net[-1] else -1
        side = best if _u(seed, day, "side") < q else -best
        return [Candidate(i, side, p["stop"], p["target"])]

    return rule


def _con():
    con = _db()
    con.execute(
        f"create table if not exists {TABLE} (run text primary key, oracle text, f real, q real, "
        "seed int, created text, result text, daily text)"
    )
    return con


def run(store, fs: list[float], qs: list[float], seeds: list[int]) -> dict[str, Any]:
    """Score every (f, q, seed) cell not already stored for this oracle version."""
    from algua.futures.continuation_real import load_sessions

    con = _con()
    done = {r[0] for r in con.execute(f"select run from {TABLE}")}
    todo = [(f, q, s) for f in fs for q in qs for s in seeds
            if f"{ORACLE_VERSION}|{f}|{q}|{s}" not in done]
    if not todo:
        return {"scored": 0, "stored": len(done)}
    sessions, _ = load_sessions(store, SPLIT)
    for f, q, s in todo:
        name = f"{ORACLE_VERSION}|{f}|{q}|{s}"
        out = evaluate_search(sessions, SPLIT, {name: (oracle(f, q, s), dict(BRACKET), "oracle")},
                              keep_daily=True)
        parts = out["ideas"][name]["partitions"]
        daily = {p: parts[p].pop("daily_net_cents") for p in parts}
        con.execute(
            f"insert into {TABLE} values (?,?,?,?,?,?,?,?)",
            (name, ORACLE_VERSION, f, q, s, datetime.now(UTC).isoformat(),
             json.dumps({"partitions": parts}), json.dumps(daily)),
        )
        con.commit()
    return {"scored": len(todo), "stored": len(done) + len(todo)}


def _upper95(k: int, n: int) -> float:
    """One-sided 95% Clopper-Pearson upper bound on a pass rate."""
    from scipy.stats import beta

    return 1.0 if k == n else round(float(beta.ppf(0.95, k + 1, n - k)), 4)


def summary(version: str = screen.CURRENT) -> dict[str, Any]:
    """Per (f, q) cell: realized edge, train t and the pass rate of each check and of the screen."""
    con = _con()
    trials = trial_count(con)
    cells: dict[tuple[float, float], list[dict[str, Any]]] = {}
    for f, q, result, daily in con.execute(
        f"select f, q, result, daily from {TABLE} where oracle = ?", (ORACLE_VERSION,)
    ):
        parts = json.loads(result)["partitions"]
        checks = screen.evaluate(parts, json.loads(daily), trials, version)
        tr = parts["train"]
        cells.setdefault((f, q), []).append({
            "r": tr["net_usd"] / tr["trades"] / R_USD if tr["trades"] else 0.0,
            "t": tr.get("daily_t_stat") or 0.0, "trades": tr["trades"], "checks": checks,
        })
    out = []
    for (f, q), runs in sorted(cells.items()):
        n, passed = len(runs), sum(all(r["checks"].values()) for r in runs)
        out.append({
            "f": f, "q": q, "runs": n, "train_trades": round(mean(r["trades"] for r in runs)),
            "r_per_trade": round(mean(r["r"] for r in runs), 3),
            "train_t": round(mean(r["t"] for r in runs), 2),
            "check_pass_rate": {k: round(sum(r["checks"][k] for r in runs) / n, 3)
                                for k in runs[0]["checks"]},
            "screen_pass_rate": round(passed / n, 3),
            "screen_pass_upper95": _upper95(passed, n),
        })
    return {"screen": version, "oracle": ORACLE_VERSION, "trials": trials, "cells": out}
