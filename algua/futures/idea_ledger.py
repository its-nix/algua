"""Score intraday MES idea files through the unchanged H4 harness and count every variant.

An idea is one file in ``algua/futures/ideas/`` (contract: ``docs/research/futures-ideas.md``).
``run`` scores each new or changed file with ``intraday_search.evaluate_search``: the H3 simulator,
the base parameters plus every ±20% neighbour, the matched random-time control and the deletion
check, on train and validation only (``load_sessions`` never reads the sealed years). Every variant
is a row in the ledger. ``report`` screens with a one-sided Bonferroni bar on the global futures
trial count, including the variants scored by hand before this ledger existed, and shows how each
idea's daily P&L correlates with the other ideas that made money in train, so the desk can prefer
members that do not move together.
"""

import hashlib
import importlib
import inspect
import json
import os
import pkgutil
import sqlite3
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from statistics import NormalDist, mean, pstdev
from typing import Any
from zoneinfo import ZoneInfo

from algua.futures.continuation_real import SPLIT
from algua.futures.intraday_ideas import Candidate
from algua.futures.intraday_search import Context, contexts, evaluate_search, summarize
from algua.futures.market import MarketSession, MESContract, MinuteBar
from algua.futures.overnight_context import load_overnight
from algua.futures.overnight_context import synthetic as synthetic_overnight

PACKAGE = "algua.futures.ideas"
# Hand-scored before the ledger: 56 intraday MES + 23 overnight MES + 9 gold (roadmap H4).
PRIOR_TRIALS = 88
ALPHA = 0.05
# A rule must propose at least this many entries on train sessions before it is scored. Activity
# uses no P&L, so gating on it adds no selection bias; an idle rule spends no counted trials.
MIN_TRAIN_SIGNALS = 40
CANDIDATE_CHECKS = (
    "train_net_positive",
    "train_t_at_bar",
    "beats_random_control",
    "neighbour_plateau",
    "deletion_robust",
    "validation_net_positive",
)


def ledger_dir() -> Path:
    from algua.config.settings import get_settings

    default = Path(get_settings().data_dir) / "idea-ledger"
    return Path(os.environ.get("ALGUA_FUTURES_IDEA_DIR", default))


def _db() -> sqlite3.Connection:
    path = ledger_dir()
    path.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path / "ledger.db")
    con.execute(
        "create table if not exists trials (variant text primary key, idea text, family text, "
        "code_hash text, params text, is_base int, created text, result text, daily text)"
    )
    con.execute(
        "create table if not exists inactive (variant text primary key, idea text, family text, "
        "created text, train_signals int)"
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


def _code_hash(module) -> str:
    return hashlib.sha256(inspect.getsource(module).encode()).hexdigest()[:16]


def _variant(code: str, params: dict) -> str:
    blob = json.dumps({"code": code, "params": params}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:20]


def _neighbour_params(params: dict[str, int]) -> list[dict[str, int]]:
    return [{**params, k: v * pct // 100} for k, v in params.items() for pct in (80, 120)]


def trial_count(con: sqlite3.Connection) -> int:
    return PRIOR_TRIALS + con.execute("select count(*) from trials").fetchone()[0]


def t_bar(trials: int) -> float:
    """One-sided Bonferroni z for ALPHA across every futures variant ever scored."""
    return round(NormalDist().inv_cdf(1 - ALPHA / max(trials, 1)), 2)


def run(store, only: list[str] | None = None) -> dict[str, Any]:
    from algua.futures.continuation_real import load_sessions

    modules = discover()
    con = _db()
    seen = {r[0] for r in con.execute("select variant from trials where is_base = 1")}
    seen |= {r[0] for r in con.execute("select variant from inactive")}
    todo = [
        hid for hid, m in modules.items()
        if (not only or hid in only)
        and _variant(_code_hash(m), m.META["params"]) not in seen
    ]
    if not todo:
        return {"scored": [], "inactive": {}, "total_trials": trial_count(con)}
    sessions, skipped = load_sessions(store)
    overnight = load_overnight(store, sessions) if store is not None else {}
    ctx = contexts(sessions, overnight)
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
            con.execute("insert or replace into inactive values (?,?,?,?,?)",
                        (_variant(code, params), hid, m.META["family"], now, signals))
            con.commit()
            inactive[hid] = signals
            continue
        try:
            out = evaluate_search(
                sessions, SPLIT, {hid: (m.rule, params, m.META["source"])}, keep_daily=True,
                overnight=overnight,
            )
            entry = out["ideas"][hid]["partitions"]
            daily = {p: entry[p].pop("daily_net_cents") for p in entry}
            result: dict[str, Any] = {"partitions": entry}
        except Exception as exc:  # noqa: BLE001 - a broken idea is recorded, not fatal
            daily, result = {}, {"error": f"{type(exc).__name__}: {exc}"[:400]}
        con.execute(
            "insert or replace into trials values (?,?,?,?,?,?,?,?,?)",
            (_variant(code, params), hid, m.META["family"], code, json.dumps(params), 1, now,
             json.dumps(result), json.dumps(daily)),
        )
        for n in _neighbour_params(params):
            con.execute(
                "insert or ignore into trials values (?,?,?,?,?,?,?,?,?)",
                (_variant(code, n), hid, m.META["family"], code, json.dumps(n), 0, now,
                 None, None),
            )
        con.commit()
        scored.append(hid)
    return {"scored": scored, "inactive": inactive, "sessions_loaded": len(sessions),
            "sessions_skipped": dict(skipped), "total_trials": trial_count(con)}


def checks(partitions: dict[str, Any], bar: float) -> dict[str, bool]:
    tr, va = partitions["train"], partitions["validation"]
    return {
        "train_net_positive": tr["net_usd"] > 0,
        "train_t_at_bar": (tr.get("daily_t_stat") or 0) >= bar,
        "beats_random_control": tr["excess_over_control_usd"] > 0,
        "neighbour_plateau": bool(tr["plateau"]),
        "deletion_robust": tr["robustness"] == "pass",
        "validation_net_positive": va["net_usd"] > 0,
    }


def _corr(a: dict[str, int], b: dict[str, int]) -> float | None:
    days = sorted(set(a) | set(b))
    x, y = [a.get(d, 0) for d in days], [b.get(d, 0) for d in days]
    sx, sy = pstdev(x), pstdev(y)
    if len(days) < 30 or not sx or not sy:
        return None
    mx, my = mean(x), mean(y)
    cov = sum((i - mx) * (j - my) for i, j in zip(x, y, strict=True)) / len(days)
    return round(cov / sx / sy, 2)


def report() -> dict[str, Any]:
    con = _db()
    total = trial_count(con)
    bar = t_bar(total)
    rows = con.execute(
        "select idea, family, result, daily from trials where is_base = 1 order by created"
    ).fetchall()
    latest = {r[0]: r for r in rows}
    ideas, train_daily = [], {}
    for hid, family, result, daily in latest.values():
        res = json.loads(result)
        if "error" in res:
            ideas.append({"id": hid, "family": family, "verdict": "error", "error": res["error"]})
            continue
        parts, d = res["partitions"], json.loads(daily)
        c = checks(parts, bar)
        failed = [k for k in CANDIDATE_CHECKS if not c[k]]
        tr, va = parts["train"], parts["validation"]
        if tr["net_usd"] > 0:
            train_daily[hid] = d["train"]
        ideas.append({
            "id": hid, "family": family,
            "verdict": "candidate" if not failed else "rejected", "failed": failed,
            "train_net_usd": tr["net_usd"], "train_t": tr.get("daily_t_stat"),
            "train_trades": tr["trades"], "train_excess_over_control_usd":
            tr["excess_over_control_usd"], "validation_net_usd": va["net_usd"],
            "validation_t": va.get("daily_t_stat"),
        })
    for idea in ideas:
        mine = train_daily.get(idea["id"])
        if mine is None:
            continue
        others: dict[str, float] = {}
        for k, v in train_daily.items():
            rho = _corr(mine, v) if k != idea["id"] else None
            if rho is not None:
                others[k] = rho
        if others:
            top = max(others, key=lambda k: abs(others[k]))
            idea["max_train_corr"] = {"with": top, "rho": others[top]}
    ideas.sort(key=lambda i: -(i.get("train_t") or -99))
    idle = con.execute(
        "select idea, family, train_signals from inactive order by created"
    ).fetchall()
    return {
        "total_trials": total, "t_bar": bar, "ideas_scored": len(ideas),
        "inactive": [{"id": i, "family": f, "train_signals": n} for i, f, n in idle],
        "candidates": [i for i in ideas if i["verdict"] == "candidate"],
        "ideas": ideas,
    }


# --- Synthetic smoke check: lets an author test a rule without any licensed data. ---

_CT = ZoneInfo("America/Chicago")
_CONTRACT = MESContract("MESH2025", date(2025, 3, 21), date(2025, 3, 13))


def _synthetic_sessions(
    n: int = 40, start: date = date(2023, 9, 1)
) -> dict[date, tuple[MinuteBar, ...]]:
    import random

    rng = random.Random(7)
    out: dict[date, tuple[MinuteBar, ...]] = {}
    day, price = start, 18000  # ticks
    while len(out) < n:
        day += timedelta(days=1)
        if day.weekday() >= 5:
            continue
        session = MarketSession(day, datetime.combine(day - timedelta(days=1), time(17), _CT),
                                datetime.combine(day, time(16), _CT), _CONTRACT)
        start = datetime.combine(day, time(8, 30), _CT)
        bars = []
        for i in range(390):
            o = price
            price += rng.choice((-2, -1, 0, 1, 2))
            hi, lo = max(o, price) + rng.randint(0, 2), min(o, price) - rng.randint(0, 2)
            begin = start + timedelta(minutes=i)
            end = begin + timedelta(minutes=1)
            op, hp, lp, cp = (Decimal(v) / 4 for v in (o, hi, lo, price))
            volume = rng.randint(50, 500)
            bars.append(MinuteBar(session, _CONTRACT, begin, end, "synthetic", end,
                                  op, hp, lp, cp, volume))
        out[day] = tuple(bars)
    return out


def check(hid: str) -> dict[str, Any]:
    """Run one idea on invented sessions and validate its candidates. No performance output."""
    module = discover()[hid]
    sessions = _synthetic_sessions()
    days = sorted(sessions)
    summaries = [summarize(sessions[d]) for d in days]
    emitted = 0
    for k, day in enumerate(days):
        bars = sessions[day]
        prior = int(sessions[days[k - 1]][-1].close * 4) if k else None
        # Every fourth invented day has no overnight trade, so rules must handle None.
        night = None if k % 4 == 3 else synthetic_overnight(bars, k)
        ctx = Context(prior, tuple(summaries[max(0, k - 200):k]), night)
        for c in module.rule(bars, ctx, dict(module.META["params"])):
            if not isinstance(c, Candidate) or not 0 <= c.index < len(bars) - 1:
                raise ValueError(f"bad candidate {c!r}")
            if c.side not in (1, -1) or c.stop <= 0 or c.target <= 0:
                raise ValueError(f"bad candidate {c!r}")
            emitted += 1
    missing = [k for k in ("family", "mechanism", "source", "params") if k not in module.META]
    if missing or not all(isinstance(v, int) for v in module.META["params"].values()):
        raise ValueError(f"META incomplete or non-integer params: {missing}")
    return {"id": hid, "synthetic_sessions": len(days), "candidates_emitted": emitted, "ok": True}
