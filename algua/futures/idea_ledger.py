"""Score intraday MES idea files in equal risk and keep every result.

An idea is one file in ``algua/futures/ideas/`` (contract: ``docs/research/futures-ideas.md``).
``run`` scores each new or changed file with ``vol_search``: the minute simulator, ADR-sized
distances, at most nine settings and the matched random-time control, on train and validation only
(``load_sessions`` never reads the sealed years). ``report`` applies screen v3's t bar to every idea
and shows how each idea's daily R correlates with the other ideas that made money in train, so the
desk can prefer members that do not move together. Scores from before 2026-12-11, in fixed ticks
and dollars, stay in the old tables and still count as trials.
"""

import hashlib
import importlib
import inspect
import json
import os
import pkgutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from algua.futures import cross_market, vol_search
from algua.futures import screen_v3 as v3
from algua.futures.continuation_real import LONG_SPLIT as SPLIT
from algua.futures.intraday_search import contexts
from algua.futures.overnight_context import load_overnight

PACKAGE = "algua.futures.ideas"
# Hand-scored before the ledger: 56 intraday MES + 23 overnight MES + 9 gold (roadmap H4).
PRIOR_TRIALS = 88
# A rule must propose at least this many entries on train sessions before it is scored. Activity
# uses no P&L, so gating on it adds no selection bias; an idle rule spends no counted trials.
MIN_TRAIN_SIGNALS = 40


def ledger_dir() -> Path:
    from algua.config.settings import get_settings

    default = Path(get_settings().data_dir) / "idea-ledger"
    return Path(os.environ.get("ALGUA_FUTURES_IDEA_DIR", default))


# ``trials_r`` holds one row per scored idea and scorer version. The older tables hold fixed-tick
# scores per variant: ``trials`` on 2019-2023 and ``trials_long`` from 2010. They are read only to
# count trials (distinct variants across both) and for ``daily``.
TRIALS, INACTIVE = "trials_r", "inactive_long"
OLD_TRIALS = ("trials", "trials_long")


# The worker's idea-run and long calibration runs share the ledger. sqlite's default 5 s wait
# made a calibration step fail with "database is locked" behind a worker write (2026-12-09).
BUSY_TIMEOUT_S = 300.0


def _db() -> sqlite3.Connection:
    path = ledger_dir()
    path.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path / "ledger.db", timeout=BUSY_TIMEOUT_S)
    for table in OLD_TRIALS:
        con.execute(
            f"create table if not exists {table} (variant text primary key, idea text, "
            "family text, code_hash text, params text, is_base int, created text, result text, "
            "daily text)"
        )
    con.execute(
        f"create table if not exists {TRIALS} (variant text, scorer text, idea text, family text, "
        "code_hash text, params text, created text, settings int, result text, daily text, "
        "primary key (variant, scorer))"
    )
    con.execute(
        f"create table if not exists {INACTIVE} (variant text primary key, idea text, "
        "family text, created text, train_signals int)"
    )
    return con


def discover() -> dict[str, Any]:
    pkg = importlib.import_module(PACKAGE)
    found = {}
    for info in pkgutil.iter_modules(pkg.__path__):
        module = importlib.import_module(f"{PACKAGE}.{info.name}")
        if module.META["id"] != info.name:
            raise ValueError(f"{info.name}: META id differs from the file name")
        found[info.name] = module
    return found


def _hash(source: str) -> str:
    return hashlib.sha256(source.encode()).hexdigest()[:16]


def _code_hash(module) -> str:
    return _hash(inspect.getsource(module))


def _variant(code: str, params: dict) -> str:
    blob = json.dumps({"code": code, "params": params}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:20]


def trial_count(con: sqlite3.Connection) -> int:
    """Every variant and setting ever scored. No check here uses it; ``algua.trials`` counts it in
    the single ledger."""
    old = con.execute("select count(*) from (" + " union ".join(
        f"select variant from {t}" for t in OLD_TRIALS) + ")").fetchone()[0]
    new = con.execute(f"select coalesce(sum(settings), 0) from {TRIALS}").fetchone()[0]
    return PRIOR_TRIALS + old + new


def live_count() -> tuple[int, Path] | None:
    """This machine's ledger count, read-only; ``None`` when there is no ledger here (none is
    created). An old or empty file without the trial tables is an error, not zero."""
    path = ledger_dir() / "ledger.db"
    if not path.exists():
        return None
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=BUSY_TIMEOUT_S)
    try:
        return trial_count(con), path
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc):
            raise ValueError(f"{path} lacks the idea ledger's tables ({exc}); open it once with "
                             "`algua futures idea-report` to add them, or point "
                             "ALGUA_FUTURES_IDEA_DIR at the real ledger") from exc
        raise  # busy or locked: retryable
    finally:
        con.close()


def run(store, only: list[str] | None = None) -> dict[str, Any]:
    from algua.futures.continuation_real import load_sessions

    modules = discover()
    con = _db()
    seen = {r[0] for r in con.execute(
        f"select variant from {TRIALS} where scorer = ?", (vol_search.ROW,))}
    seen |= {r[0] for r in con.execute(f"select variant from {INACTIVE}")}
    todo = [
        hid for hid, m in modules.items()
        if (not only or hid in only)
        and _variant(_code_hash(m), m.META["params"]) not in seen
    ]
    if not todo:
        return {"scored": [], "inactive": {}, "total_trials": trial_count(con)}
    sessions, skipped = load_sessions(store, SPLIT)
    overnight = load_overnight(store, sessions, SPLIT) if store is not None else {}
    markets = cross_market.load(store.data_dir, SPLIT.sealed_start) if store is not None else {}
    if store is not None and not markets:  # ideas reading ctx.markets would score as idle
        raise RuntimeError("cross-market cache missing: run `algua futures build-markets`")
    ctx = contexts(sessions, overnight, markets)
    train_days = [d for d in sorted(sessions) if SPLIT.partition(d) == "train"]
    scored, inactive = [], {}
    for hid in todo:
        m = modules[hid]
        params, code = m.META["params"], _code_hash(m)
        now = datetime.now(UTC).isoformat()
        try:
            signals = sum(len(m.rule(sessions[d], ctx[d], dict(params))) for d in train_days)
        except Exception:  # noqa: BLE001 - scored below, where the error is recorded
            signals = MIN_TRAIN_SIGNALS
        if signals < MIN_TRAIN_SIGNALS:
            con.execute(f"insert or replace into {INACTIVE} values (?,?,?,?,?)",
                        (_variant(code, params), hid, m.META["family"], now, signals))
            con.commit()
            inactive[hid] = signals
            continue
        try:
            s = vol_search.score(sessions, SPLIT, m.rule, params, ctx)
            result = vol_search.verdict(s, m.META.get("regime"))
            kept, tried = result["params"], len(s.grid)
            daily = {} if kept is None else {
                d.isoformat(): round(float(r), 4)
                for d, r, on in zip(s.days, s.daily[s.grid.index(kept)], s.train, strict=True)
                if on and r}
            result["sessions"] = int(s.train.sum())
            if s.errors:
                result["setting_errors"] = s.errors
        except Exception as exc:  # noqa: BLE001 - a broken idea is recorded, not fatal
            daily, tried, result = {}, 1, {"error": f"{type(exc).__name__}: {exc}"[:400]}
        con.execute(
            f"insert or replace into {TRIALS} values (?,?,?,?,?,?,?,?,?,?)",
            (_variant(code, params), vol_search.ROW, hid, m.META["family"], code,
             json.dumps(params), now, tried, json.dumps(result), json.dumps(daily)),
        )
        con.commit()
        scored.append(hid)
    return {"scored": scored, "inactive": inactive, "sessions_loaded": len(sessions),
            "sessions_skipped": dict(skipped), "total_trials": trial_count(con)}


def _failed(result: dict[str, Any]) -> list[str]:
    checks = {"train_t_at_bar": result.get("train_t", float("-inf")) >= v3.T_MIN,
              **result["checks"]}
    return [k for k, passed in checks.items() if not passed]


def _correlations(daily: dict[str, dict[str, float]], sessions: int) -> dict[str, dict[str, Any]]:
    """Each idea's strongest daily correlation with another, over all train sessions."""
    ids = list(daily)
    days = {d: i for i, d in enumerate(sorted(set().union(*daily.values())))} if ids else {}
    grid = np.zeros((len(ids), max(sessions, len(days))))  # sessions nobody traded stay zero
    for k, hid in enumerate(ids):
        for d, r in daily[hid].items():
            grid[k, days[d]] = r
    if len(ids) < 2:
        return {}
    rho = np.asarray(np.corrcoef(grid)) - np.eye(len(ids))
    top = np.abs(rho).argmax(axis=1)
    return {hid: {"with": ids[j], "rho": round(float(rho[k, j]), 2)}
            for k, (hid, j) in enumerate(zip(ids, top, strict=True))}


def report() -> dict[str, Any]:
    con = _db()
    rows = con.execute(
        f"select idea, family, result, daily from {TRIALS} where scorer = ? order by created",
        (vol_search.ROW,),
    ).fetchall()
    ideas, winners, sessions = [], {}, 0
    for hid, family, result, daily in {r[0]: r for r in rows}.values():
        res = json.loads(result)
        if "error" in res:
            ideas.append({"id": hid, "family": family, "verdict": "error", "error": res["error"]})
            continue
        failed = _failed(res)
        sessions = max(sessions, res["sessions"])
        if res.get("train_r", 0) > 0:
            winners[hid] = json.loads(daily)
        ideas.append({
            "id": hid, "family": family, "verdict": "rejected" if failed else "candidate",
            "failed": failed, "params": res["params"],
            **{k: res.get(k) for k in (
                "train_t", "train_r", "train_trades", "r_per_trade", "control_r",
                "others_positive", "train_r_without_best_days", "validation_r")},
        })
    top = _correlations(winners, sessions)
    for idea in ideas:
        if idea["id"] in top:
            idea["max_train_corr"] = top[idea["id"]]
    ideas.sort(key=lambda i: -(i["train_t"] if i.get("train_t") is not None else -99))
    idle = con.execute(
        f"select idea, family, train_signals from {INACTIVE} order by created"
    ).fetchall()
    return {
        "screen": v3.SCREEN, "t_min": v3.T_MIN, "total_trials": trial_count(con),
        "units": "R per trade's own stop; research costs restated at one index level",
        "ideas_scored": len(ideas),
        "inactive": [{"id": i, "family": f, "train_signals": n} for i, f, n in idle],
        "candidates": [i for i in ideas if i["verdict"] == "candidate"],
        "ideas": ideas,
    }


def exam_inputs(path: Path) -> dict[str, Any]:
    """What the blind judge needs from research about a candidate: setting, sizing and evidence."""
    row = _db().execute(
        f"select result from {TRIALS} where idea = ? and code_hash = ? and scorer = ?",
        (path.stem, _hash(path.read_text()), vol_search.ROW),
    ).fetchone()
    result = json.loads(row[0]) if row else {"error": "this exact file was never scored"}
    if "error" in result or (failed := _failed(result)):
        raise ValueError(f"{path.stem} is not a candidate: {result.get('error') or failed}")
    return {k: result[k] for k in ("params", "converted", "research")}


def daily(hid: str) -> dict[str, dict[str, int]]:
    """The last fixed-tick score's daily net cents per partition (empty if there is none)."""
    row = _db().execute(
        f"select daily from {OLD_TRIALS[-1]} where idea = ? and is_base = 1 "
        "order by created desc limit 1", (hid,),
    ).fetchone()
    return json.loads(row[0]) if row and row[0] else {}
