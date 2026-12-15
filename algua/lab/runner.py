"""Discover hypothesis files, score every unseen variant, record each in the lab ledger.

A hypothesis is a module in ``algua/lab/hypotheses/`` with ``META`` (id, family, dataset,
mechanism, source, params, optional mode) and ``weights(panel, **params) -> DataFrame``.
Every scored variant (base and each neighbour) is one trial. The deflated Sharpe and every
verdict use the single ledger's count (``algua.trials``, all research systems), not this
ledger's own. A changed file is a new variant and is counted again.
"""

import hashlib
import importlib
import inspect
import json
import pkgutil
import sqlite3
import traceback
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from typing import Any

from algua.lab import evaluate as ev
from algua.lab.data import SEALED_START, lab_dir, load
from algua.trials import ledger as trial_ledger

PACKAGE = "algua.lab.hypotheses"
REQUIRED = ("id", "family", "dataset", "mechanism", "source", "params")


def _db() -> sqlite3.Connection:
    path = lab_dir() / "ledger.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=60)
    con.execute(
        "create table if not exists trials (variant text primary key, hypothesis text, "
        "family text, dataset text, code_hash text, params text, is_base int, created text, "
        "sharpe_train real, verdict text, failed text, result text)"
    )
    con.execute(
        "create table if not exists judged (hypothesis text, variant text primary key, "
        "created text, outcome text)"
    )
    return con


def live_variants() -> list[str] | None:
    """This machine's lab ledger variant ids, read-only; ``None`` when there is none here."""
    path = lab_dir() / "ledger.db"
    if not path.exists():
        return None
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=60)
    try:
        return [r[0] for r in con.execute("select variant from trials")]
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc):
            raise ValueError(f"{path} is not a lab ledger: {exc}") from exc
        raise
    finally:
        con.close()


def trial_basis(con: sqlite3.Connection) -> dict[str, Any]:
    """The single ledger's count (``algua.trials``) with every variant this ledger holds and the
    futures idea ledger on this machine, if any; says which machine ledgers it read."""
    from algua.futures.idea_ledger import ledger_dir, live_count

    futures = live_count()
    live = {"futures_ideas": futures[0]} if futures else {}
    out = trial_ledger.count(live, [r[0] for r in con.execute("select variant from trials")])
    out.pop("lab_unrecorded")
    out["futures_ledger"] = str(futures[1]) if futures else f"absent ({ledger_dir()})"
    return out


def global_trials(con: sqlite3.Connection) -> int:
    """``trial_basis(con)["total"]``: the count the deflated Sharpe and every verdict use."""
    return int(trial_basis(con)["total"])


def discover() -> dict[str, Any]:
    pkg = importlib.import_module(PACKAGE)
    out = {}
    for info in pkgutil.iter_modules(pkg.__path__):
        if info.name.startswith("_"):
            continue
        module = importlib.import_module(f"{PACKAGE}.{info.name}")
        meta = getattr(module, "META", None)
        if not isinstance(meta, dict) or not all(k in meta for k in REQUIRED):
            raise ValueError(f"{info.name}: META needs {REQUIRED}")
        if meta["id"] in out:
            raise ValueError(f"duplicate hypothesis id {meta['id']}")
        out[meta["id"]] = module
    return out


def _code_hash(module) -> str:
    """Hash the file plus every other hypothesis it imports (a combination's sleeves), so editing
    a sleeve makes the combination a new, counted variant. Plain files hash as before."""
    source = inspect.getsource(module)
    sleeves = sorted(
        {v for v in vars(module).values()
         if inspect.ismodule(v) and v.__name__.startswith(PACKAGE + ".") and v is not module},
        key=lambda v: v.__name__,
    )
    for sleeve in sleeves:
        source += "\n# sleeve " + sleeve.__name__ + "\n" + inspect.getsource(sleeve)
    return hashlib.sha256(source.encode()).hexdigest()[:16]


def _variant(code: str, params: dict) -> str:
    blob = json.dumps({"code": code, "params": params}, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:20]


def evaluate_one(hid: str, trials_total: int) -> dict[str, Any]:
    module = discover()[hid]
    meta = module.META
    mode = meta.get("mode", "close_to_close")
    panel = load(meta["dataset"])
    code = _code_hash(module)

    def run(params: dict) -> tuple[Any, dict]:
        w = ev.clean_weights(panel, module.weights(panel, **params))
        return w, ev.score(panel, w, mode)

    try:
        w, base = run(meta["params"])
        others = [run(p)[1] for p in ev.neighbours(meta["params"])]
        is_causal = ev.causal(panel, module.weights, meta["params"], w)
        observed = ev.train_gross_sharpe(panel, w, mode)
        placebo = ev.placebo_p(panel, w, mode, observed, seed=int(code[:8], 16))
        trials = max(trials_total, 1 + len(others))
        inputs = ev.dsr_inputs(base.pop("_train_net"))
        dsr = ev.dsr_from(inputs, trials)
        sharpes = [o["train"].get("sharpe", 0.0) for o in others]
        result = {**base, "neighbour_train_sharpes": sharpes, "placebo_p": placebo,
                  "deflated_sharpe": dsr, "dsr_inputs": inputs, "causal": is_causal,
                  "trials_at_scoring": trials,
                  "checks": ev.checks(base, sharpes, placebo, dsr, is_causal)}
        decision, failed = ev.decide(result, trials)
    except Exception as exc:  # a broken hypothesis is recorded, never fatal to the campaign
        others, decision = [], "error"
        failed = [f"{type(exc).__name__}: {exc}"[:300]]
        result = {"traceback": traceback.format_exc()[-1500:]}
    return {"hypothesis": hid, "meta": {k: meta[k] for k in REQUIRED}, "mode": mode,
            "code": code, "verdict": decision, "failed": failed, "result": result,
            "neighbours": len(others)}


def _record(con: sqlite3.Connection, row: dict) -> None:
    meta, code = row["meta"], row["code"]
    now = datetime.now(UTC).isoformat(timespec="seconds")
    sharpe = row["result"].get("train", {}).get("sharpe")
    con.execute(
        "insert or replace into trials values (?,?,?,?,?,?,?,?,?,?,?,?)",
        (_variant(code, meta["params"]), row["hypothesis"], meta["family"], meta["dataset"],
         code, json.dumps(meta["params"]), 1, now, sharpe, row["verdict"],
         json.dumps(row["failed"]), json.dumps(row["result"], default=str)),
    )
    for i in range(row["neighbours"]):  # neighbours count as trials too
        con.execute(
            "insert or ignore into trials (variant, hypothesis, family, dataset, code_hash, "
            "is_base, created, verdict) values (?,?,?,?,?,0,?,'neighbour')",
            (_variant(code, {"n": i, **meta["params"]}), row["hypothesis"], meta["family"],
             meta["dataset"], code, now),
        )
    con.commit()


def run_campaign(only: list[str] | None = None, workers: int = 4, force: bool = False):
    modules = discover()
    con = _db()
    seen = {r[0] for r in con.execute("select variant from trials where is_base=1")}
    todo = [
        hid for hid, m in modules.items()
        if (not only or hid in only)
        and (force or _variant(_code_hash(m), m.META["params"]) not in seen)
    ]
    # Count every variant this run will add before scoring any of them.
    planned = sum(1 + len(ev.neighbours(modules[h].META["params"])) for h in todo)
    basis = trial_basis(con)
    trials = int(basis["total"]) + planned
    rows = []
    with ProcessPoolExecutor(max(1, workers)) as pool:
        for row in pool.map(evaluate_one, todo, [trials] * len(todo)):
            _record(con, row)
            rows.append(_summary(row))
    return {"scored": len(rows), "skipped_unchanged": len(modules) - len(todo),
            "trials_at_scoring": trials, "trial_basis_before_scoring": basis,
            "lab_trials": con.execute("select count(*) from trials").fetchone()[0],
            "results": sorted(rows, key=lambda r: -(r["train_alpha_t"] or -99))}


def _summary(row: dict) -> dict:
    res = row["result"]
    t, v = res.get("train", {}), res.get("validation", {})
    return {"id": row["hypothesis"], "family": row["meta"]["family"],
            "dataset": row["meta"]["dataset"], "verdict": row["verdict"],
            "train_sharpe": t.get("sharpe"), "train_alpha_t": t.get("alpha_t"),
            "validation_sharpe": v.get("sharpe"), "placebo_p": res.get("placebo_p"),
            "dsr": res.get("deflated_sharpe"), "failed": row["failed"]}


def report(top: int = 30) -> dict:
    con = _db()
    rows = con.execute(
        "select hypothesis, family, dataset, verdict, failed, result from trials "
        "where is_base=1 order by created"
    ).fetchall()
    latest: dict[str, tuple] = {r[0]: r for r in rows}
    basis = trial_basis(con)
    total = int(basis["total"])
    summaries = []
    for hid, family, dataset, verdict, failed, result in latest.values():
        res = json.loads(result or "{}")
        failures = json.loads(failed or "[]")
        if "checks" in res:  # re-judge at the current single-ledger count
            verdict, failures = ev.decide(res, total)
            res["deflated_sharpe"] = ev.dsr_from(res["dsr_inputs"], total)
        summaries.append(_summary({"hypothesis": hid, "meta": {"family": family,
                                   "dataset": dataset}, "verdict": verdict,
                                   "failed": failures, "result": res}))
    summaries.sort(key=lambda r: -(r["train_alpha_t"] or -99))
    judged = dict(con.execute("select hypothesis, outcome from judged").fetchall())
    families: dict[str, int] = {}
    for s in summaries:
        families[s["family"]] = families.get(s["family"], 0) + 1
    return {
        "hypotheses": len(summaries),
        "total_trials": total,
        "lab_trials": con.execute("select count(*) from trials").fetchone()[0],
        "trial_basis": basis,
        "families": families,
        "datasets": sorted({s["dataset"] for s in summaries}),
        # A judged hypothesis is spent: it never returns to the survivor list.
        "survivors": [s for s in summaries if s["verdict"] == "survivor" and s["id"] not in judged],
        "judged": judged,
        "errors": [s["id"] for s in summaries if s["verdict"] == "error"],
        "top": summaries[:top],
    }


def judge(hid: str) -> dict:
    """Single-use sealed screen for a survivor. Reports pass/fail/inconclusive only."""
    con = _db()
    module = discover()[hid]
    meta = module.META
    variant = _variant(_code_hash(module), meta["params"])
    row = con.execute("select result from trials where variant=?", (variant,)).fetchone()
    basis = trial_basis(con)
    total = int(basis["total"])
    res = json.loads(row[0] or "{}") if row else {}
    if "checks" not in res or ev.decide(res, total)[0] != "survivor":
        raise ValueError("only an unchanged survivor variant may be judged")
    if con.execute("select 1 from judged where hypothesis=?", (hid,)).fetchone():
        raise ValueError("this hypothesis has already used the sealed window")
    mode = meta.get("mode", "close_to_close")
    panel = load(meta["dataset"], sealed=True)
    w = ev.clean_weights(panel, module.weights(panel, **meta["params"]))
    net = ev.net_returns(panel, w, mode, cost_mult=2.0)
    net = net[net.index >= SEALED_START]
    bench = panel.close[panel.benchmark].pct_change().shift(-1)
    m = ev.segment_metrics(net, bench, panel.periods_per_year)
    if m["bars"] < 60 or not m.get("active"):
        outcome = "inconclusive"
    else:
        outcome = "pass" if m["sharpe"] > 0 and m["alpha_t"] >= 1.645 else "fail"
    con.execute("insert into judged values (?,?,?,?)",
                (hid, variant, datetime.now(UTC).isoformat(timespec="seconds"), outcome))
    con.commit()
    return {"hypothesis": hid, "sealed_outcome": outcome, "trial_basis": basis}

