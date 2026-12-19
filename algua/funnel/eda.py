"""Exploratory views of one idea's trades: the data of its EDA page (owner approval, 2026-12-19).

Pure: from a ``Score`` over a window inside the training years and the scorer that made it, this
computes each view as plain JSON. Nothing here decides a verdict; the screen does
(``steps.screen``). The views follow the Algovibes battery notes (research logs, 2026-12-18).

- R is net of costs and per filled trade, unless its key says ``total`` (a sum over the window).
- Hours are the Chicago clock hour of the decision minute; a session is labelled by the day it
  ends, so a 17:00 trade counts on the next weekday.
- How far a trade went against and for us is read from the minute bars it was open in, the exit
  price included, from the planned entry: the fill minute counts whole, so it can overstate.
- The coin flip and late entry are the screen's own replays (``funnel.attacks``); nearby settings
  are only those the screen already scored and recorded, so this page adds no trial (rule 4).
- ``window`` refuses the sealed years and the validation year, which is a gate before the exam.
"""

from collections.abc import Sequence
from datetime import date
from typing import Any

import numpy as np

from algua.funnel import steps
from algua.funnel.attacks import DELAY, SHOWN, coin_runs, delayed, sides
from algua.funnel.engine import gross_r, net_r
from algua.funnel.panel import MINUTES
from algua.funnel.score import Score, Scorer
from algua.funnel.shape import shape
from algua.markets.specs import SEALED, VALIDATION_START

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")  # a session is a weekday, normally
BIN, LOW, HIGH = 0.25, -2.0, 6.0  # R per trade histogram; trades outside go to the end bins
POINTS = 500  # samples of the growth line
SCATTER = 1500  # trades shown in the excursion charts
MIN_PART = 20  # trades a part needs before a flag reads anything into it


def window(first: date | None = None, last: date | None = None) -> steps.Window:
    """The training years by default; refuses the validation and sealed years."""
    first, last = first or steps.TRAINING[0], last or steps.TRAINING[1]
    if last > SEALED:
        raise ValueError(f"the sealed years from {SEALED} are for the blind judge only (rule 3)")
    if last > VALIDATION_START:
        raise ValueError(f"the validation year from {VALIDATION_START} is a gate before the exam; "
                         f"end the window by {VALIDATION_START}")
    if not first < last:
        raise ValueError("the window's start must come before its end")
    return first, last


def trades(scorer: Scorer, score: Score) -> dict[str, np.ndarray]:
    """One entry per filled trade, in the order they were decided."""
    row = {d: i for i, d in enumerate(scorer.panel.days)}
    out: dict[str, list[Any]] = {k: [] for k in (
        "net", "gross", "side", "market", "hour", "weekday", "year", "day", "outcome", "against",
        "for_us", "col")}
    for col, trade, fill in score.fills:
        if fill.entry_minute is None:
            continue
        day, sign = score.days[col], trade.side
        bars = scorer.panel.bars[trade.market][row[day]]
        last = MINUTES if fill.exit_minute is None else fill.exit_minute
        seen = np.asarray(bars[fill.entry_minute : last])
        moved = sign * (fill.exit - fill.entry)
        worst = best = 0
        if len(seen):  # a long fears the lowest low and hopes for the highest high
            high, low = int(seen[:, 1].max()), int(seen[:, 2].min())
            worst, best = (low - fill.entry, high - fill.entry) if sign > 0 else (
                fill.entry - high, fill.entry - low)
        wild = bool(score.wild[score.markets.index(trade.market), col])
        for key, value in (
                ("net", net_r(trade, fill)), ("gross", gross_r(trade, fill)),
                ("side", "long" if sign > 0 else "short"), ("market", trade.market),
                ("hour", (17 + trade.index // 60) % 24), ("weekday", WEEKDAYS[day.weekday()]),
                ("year", day.year), ("day", "wild" if wild else "calm"), ("outcome", fill.outcome),
                ("against", max(0, -min(worst, moved)) / trade.stop),
                ("for_us", max(0, best, moved) / trade.stop), ("col", col)):
            out[key].append(value)
    return {k: np.array(v) for k, v in out.items()}


def views(scorer: Scorer, score: Score, params: dict[str, int],
          scored_nearby: Sequence[tuple[dict[str, int], dict[str, Any]]] = ()) -> dict[str, Any]:
    """Every view of the page. ``scored_nearby`` holds the screen's recorded nearby settings."""
    on = np.ones(len(score.days), dtype=bool)
    t = trades(scorer, score)
    net = t["net"].astype(float)
    total, gross = float(net.sum()), float(t["gross"].astype(float).sum())
    n = len(net)
    fields = shape(score, on)
    head = {**fields["per_trade"], **fields["path"], "r_total": _r(total),
            "gross_r_per_trade": _r(gross / n) if n else None,
            "cost_r_per_trade": _r((gross - total) / n) if n else None}
    out: dict[str, Any] = {
        "headline": head,
        "growth": _growth(score),
        "histogram": _histogram(net),
        "by_year": _groups(t, "year"),
        "by_hour": _groups(t, "hour"),
        "by_weekday": _groups(t, "weekday", [d for k, d in enumerate(WEEKDAYS)
                                            if k < 5 or d in set(t["weekday"].tolist())]),
        "by_side": _groups(t, "side", ("long", "short")),
        "by_day_kind": _groups(t, "day", ("calm", "wild")),
        "by_market": _groups(t, "market"),
        "outcomes": {"filled": _groups(t, "outcome"), "unfilled": _unfilled(score)},
        "costs": {"gross_r_total": _r(gross), "net_r_total": _r(total), "cost_r_total":
                  _r(gross - total), "cost_r_per_trade": head["cost_r_per_trade"],
                  "cost_share_of_gross": _r((gross - total) / gross) if gross > 0 else None,
                  "limit_r_per_trade": steps.MAX_COST_R},
        "excursions": _excursions(t),
        "attacks": _attacks(scorer, score, on, total, n),
        "nearby": _nearby(params, scored_nearby, total),
        "streaks": _streaks(net, head["longest_losing_streak"]),
    }
    out["flags"] = flags(out)
    return out


def _r(x: float) -> float:
    return round(float(x), 3)


def _groups(t: dict[str, np.ndarray], key: str, order: Sequence[Any] | None = None
            ) -> list[dict[str, Any]]:
    """R per trade first, then the total, for each part of ``key``; every part in ``order``."""
    rows = []
    for part in order if order is not None else sorted(set(t[key].tolist())):
        on = t[key] == part
        r, g = t["net"][on].astype(float), t["gross"][on].astype(float)
        k = int(on.sum())
        rows.append({"part": part.item() if isinstance(part, np.generic) else part, "trades": k,
                     "r_per_trade": _r(r.mean()) if k else None, "r_total": _r(r.sum()),
                     "win_rate": _r((r > 0).mean()) if k else None,
                     "gross_r_per_trade": _r(g.mean()) if k else None,
                     "cost_r_per_trade": _r((g - r).mean()) if k else None})
    return rows


def _growth(score: Score) -> dict[str, Any]:
    """Summed daily R from the window's start, and its fall from the high so far."""
    path = np.cumsum(score.total())
    fall = np.maximum.accumulate(np.maximum(path, 0)) - path
    if not len(path):
        return {"dates": [], "r_total": [], "drawdown_r": []}
    at = np.unique(np.r_[np.linspace(0, len(path) - 1, min(len(path), POINTS)).astype(int),
                        int(fall.argmax()), int(path.argmax())])
    return {"dates": [score.days[i].isoformat() for i in at], "r_total": [_r(path[i]) for i in at],
            "drawdown_r": [_r(-fall[i]) for i in at]}


def _histogram(net: np.ndarray) -> dict[str, Any]:
    edges = np.arange(LOW, HIGH + BIN / 2, BIN)
    counts = np.histogram(np.clip(net, LOW, HIGH - 1e-9), edges)[0] if len(net) else edges[1:] * 0
    return {"edges": [_r(e) for e in edges], "counts": [int(c) for c in counts],
            "below": int((net < LOW).sum()), "above": int((net >= HIGH).sum())}


def _unfilled(score: Score) -> dict[str, int]:
    out: dict[str, int] = {}
    for _, _, fill in score.fills:
        if fill.entry_minute is None:
            out[fill.outcome] = out.get(fill.outcome, 0) + 1
    return dict(sorted(out.items()))


def _excursions(t: dict[str, np.ndarray]) -> dict[str, Any]:
    net = t["net"].astype(float)
    against, for_us = t["against"].astype(float), t["for_us"].astype(float)
    keep = np.linspace(0, len(net) - 1, min(len(net), SCATTER)).astype(int) if len(net) else ()
    won, lost = net > 0, net < 0
    return {
        "points": [[_r(against[i]), _r(for_us[i]), _r(net[i])] for i in keep],
        "winners_against_median_r": _r(np.median(against[won])) if won.any() else None,
        "losers_for_us_median_r": _r(np.median(for_us[lost])) if lost.any() else None,
        "losers_up_1r_first": int((for_us[lost] >= 1).sum()), "losers": int(lost.sum()),
        "winners_down_half_r_first": int((against[won] >= 0.5).sum()), "winners": int(won.sum())}


def _attacks(scorer: Scorer, score: Score, on: np.ndarray, total: float, n: int
             ) -> dict[str, Any]:
    coin = coin_runs(*sides(scorer, score, on))
    late = []
    for k in (DELAY, *SHOWN):
        moved = delayed(scorer, score, k, on)
        filled, r = int(moved.trades.sum()), float(moved.total().sum())
        late.append({"minutes": k, "trades": filled, "r_total": _r(r),
                     "r_per_trade": _r(r / filled) if filled else None, "decides": k == DELAY})
    p95 = float(np.percentile(coin, steps.COIN_SHARE))
    return {
        "coin": {"draws": len(coin), "p5_r_total": _r(np.percentile(coin, 5)),
                 "median_r_total": _r(np.median(coin)), "p95_r_total": _r(p95),
                 "median_r_per_trade": _r(np.median(coin) / n) if n else None,
                 "idea_r_total": _r(total), "idea_r_per_trade": _r(total / n) if n else None,
                 "share_below_idea": _r((coin < total).mean()), "idea_beats_p95": total > p95,
                 "histogram": _spread(coin)},
        "late": late}


def _spread(values: np.ndarray, bins: int = 30) -> dict[str, Any]:
    counts, edges = np.histogram(values, bins)
    return {"edges": [_r(e) for e in edges], "counts": [int(c) for c in counts]}


def _nearby(params: dict[str, int], scored: Sequence[tuple[dict[str, int], dict[str, Any]]],
            total: float) -> dict[str, Any]:
    """The screen's nearby settings, laid out by parameter: lower and higher than the idea's."""
    rows: dict[str, dict[str, Any]] = {}
    for near in steps.nearby(params):
        name = next(k for k in near if near[k] != params[k])
        found = next((got for p, got in scored if p == near), None)
        cell = {"value": near[name], "scored": found is not None,
                "under_2r": bool(found and found.get("under_2r")),
                "r_total": _r(found["net_r"]) if found and "net_r" in found else None}
        row = rows.setdefault(name, {"param": name, "base": params[name], "lower": None,
                                     "higher": None})
        row["lower" if near[name] < params[name] else "higher"] = cell
    return {"idea_r_total": _r(total), "rows": list(rows.values()),
            "scored": any(c and c["scored"] for r in rows.values() for c in (r["lower"],
                                                                             r["higher"]))}


def _streaks(net: np.ndarray, longest: int) -> dict[str, Any]:
    runs, run = [], 0
    for x in [*net.tolist(), 0.0]:
        if x < 0:
            run += 1
        elif run:
            runs.append(run)
            run = 0
    lengths = np.bincount(runs) if runs else np.zeros(1, int)
    return {"longest": longest, "runs": len(runs),
            "by_length": [{"length": k, "count": int(c)} for k, c in enumerate(lengths) if c]}


FLAGS = {
    "long_side_only": "The longs make the money and the shorts do not: a rising market may be "
                      "paying the longs, not the signal.",
    "short_side_only": "The shorts make the money and the longs do not: a falling stretch may be "
                       "paying the shorts, not the signal.",
    "one_hour": "One entry hour makes most of the profit; the rest of the day adds little or "
                "loses.",
    "one_year": "One year makes most of the profit.",
    "costs_eat_edge": "Profitable before costs, losing after them: costs eat the edge.",
    "costs_over_limit": "Costs are over 0.1R a trade: the stop is too tight for the market's "
                        "costs.",
    "coin_as_good": "A coin for each trade's side does as well (95th percentile): the side "
                    "the idea picks adds nothing.",
    "late_entry_fades": "Decided a minute later, the same trades lose: the edge sits in one "
                        "minute.",
    "mostly_stopped": "Over 60% of the trades end at their stop.",
    "time_trims_wins": "More trades end at a time exit than at the target, and the payoff is under "
                       "2: time exits trim the wins.",
    "one_kind_of_day": "Only calm or only wild days make money; the other kind loses.",
    "losers_were_winning": "Over a third of the losers were 1R up first: the exit gives it back.",
    "under_2r_design": "Some trades aim under 2R: an idea from before the 2R rule (funnel-3).",
}


def flags(v: dict[str, Any]) -> list[str]:
    """Patterns worth a look, in ``FLAGS`` order; each needs enough trades to mean anything."""
    head, found = v["headline"], set()
    side = {g["part"]: g for g in v["by_side"]}

    def pays(g: dict[str, Any]) -> bool:
        return g["trades"] >= MIN_PART and g["r_total"] > 0

    def fails(g: dict[str, Any]) -> bool:
        return g["trades"] < MIN_PART or g["r_total"] <= 0

    if pays(side["long"]) and fails(side["short"]):
        found.add("long_side_only")
    if pays(side["short"]) and fails(side["long"]):
        found.add("short_side_only")
    for key, name in (("by_hour", "one_hour"), ("by_year", "one_year")):
        gains = [g["r_total"] for g in v[key] if g["r_total"] > 0]
        if head["r_total"] > 0 and len(v[key]) > 1 and max(gains) > 0.6 * sum(gains):
            found.add(name)
    costs, trades_ = v["costs"], head["trades"]
    if trades_ >= MIN_PART and costs["gross_r_total"] > 0 >= costs["net_r_total"]:
        found.add("costs_eat_edge")
    if trades_ and (head["cost_r_per_trade"] or 0) > steps.MAX_COST_R:
        found.add("costs_over_limit")
    if trades_ >= MIN_PART and not v["attacks"]["coin"]["idea_beats_p95"]:
        found.add("coin_as_good")
    if head["r_total"] > 0 and v["attacks"]["late"][0]["r_total"] <= 0:
        found.add("late_entry_fades")
    ended = {g["part"]: g["trades"] for g in v["outcomes"]["filled"]}
    if trades_ >= MIN_PART and ended.get("stop", 0) > 0.6 * trades_:
        found.add("mostly_stopped")
    if trades_ >= MIN_PART and ended.get("target", 0) < ended.get("time_exit", 0) + ended.get(
            "force_flat", 0) and (head["payoff"] or 0) < 2:
        found.add("time_trims_wins")
    kinds = v["by_day_kind"]
    if sum(pays(g) for g in kinds) == 1 and sum(g["r_total"] < 0 for g in kinds) == 1:
        found.add("one_kind_of_day")
    ex = v["excursions"]
    if ex["losers"] >= MIN_PART and ex["losers_up_1r_first"] > ex["losers"] / 3:
        found.add("losers_were_winning")
    return [k for k in FLAGS if k in found]
