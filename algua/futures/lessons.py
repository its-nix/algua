"""Mechanical lessons from the idea ledger for the worker prompt (funnel spec §5.8).

Bounded in size however large the ledger grows: aggregates by family and source kind, the checks
that fail most, and the strongest ideas so far. Aggregates of train and validation results only;
nothing from the holdout. Existing ideas are files in the worker's own checkout
(``algua/futures/ideas/``), so the prompt points there for duplicate checks instead of listing
every id.
"""

from collections import Counter
from statistics import mean
from typing import Any

TOP = 25


def _fmt(v: float | None) -> str:
    return "-" if v is None else f"{v:.2f}"


def render(report: dict[str, Any], cycles: list[dict[str, Any]]) -> str:
    ideas = [i for i in report["ideas"] if i["verdict"] != "error"]
    errors = len(report["ideas"]) - len(ideas)
    bar = f"t bar {report['t_bar']}" if report.get("screen") == "v1" else "fixed calibrated t"
    lines = [
        f"Screen {report.get('screen', 'v1')} ({bar}). Ideas scored: {report['ideas_scored']}; "
        f"candidates: {len(report['candidates'])}; errors: {errors}; too idle to score: "
        f"{len(report.get('inactive', []))}. Variants counted: {report['total_trials']}.",
        "",
        "Existing ideas are the files in algua/futures/ideas/ of your checkout: read their names, "
        "META and mechanisms before writing, and never resubmit a mechanism already there.",
        "",
        "By family (ideas, mean train t, share beating random timing, share with train net > 0):",
    ]
    fams: dict[str, list[dict[str, Any]]] = {}
    for i in ideas:
        fams.setdefault(i["family"], []).append(i)
    for fam, rows in sorted(fams.items(), key=lambda kv: -mean(r["train_t"] or 0 for r in kv[1])):
        lines.append(
            f"- {fam}: {len(rows)}, {mean(r['train_t'] or 0 for r in rows):.2f}, "
            f"{sum(r['train_excess_over_control_usd'] > 0 for r in rows) / len(rows):.0%}, "
            f"{sum(r['train_net_usd'] > 0 for r in rows) / len(rows):.0%}")
    failed = Counter(f for i in ideas for f in i["failed"])
    lines += ["", "Checks failed most: " + ", ".join(f"{k} {v}" for k, v in failed.most_common())]
    by_id = {i["id"]: i for i in ideas}
    kinds: dict[str, list[float]] = {}
    pulls: Counter[str] = Counter()
    for c in cycles:
        kind = (c.get("source") or {}).get("kind")
        if not kind:
            continue
        pulls[kind] += 1
        kinds.setdefault(kind, []).extend(
            by_id[x]["train_t"] or 0 for x in c.get("from_source") or [] if x in by_id)
    if pulls:
        lines += ["", "Outside sources (pulls, ideas written from them, best train t):"]
        lines += [f"- {k}: {pulls[k]}, {len(kinds.get(k, []))}, "
                  f"{_fmt(max(kinds[k])) if kinds.get(k) else '-'}" for k in sorted(pulls)]
    top = sorted(ideas, key=lambda i: -(i["train_t"] or -99))[:TOP]
    lines += ["", f"Strongest {len(top)} ideas (train net $, train t, trades, excess over "
              "random $, validation net $, failed checks):"]
    lines += [f"- {i['id']} ({i['family']}): {_fmt(i['train_net_usd'])}, {_fmt(i['train_t'])}, "
              f"{i['train_trades']}, {_fmt(i['train_excess_over_control_usd'])}, "
              f"{_fmt(i['validation_net_usd'])}, {', '.join(i['failed']) or 'none'}" for i in top]
    return "\n".join(lines)
