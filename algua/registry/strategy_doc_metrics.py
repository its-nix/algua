"""Latest public run metrics for the optional strategy-doc export, read from the ``runs`` table.

The vault doc used to read these from MLflow. The registry ``runs`` table is authoritative and
records every evaluation, including runs made without ``--track``, so the export now reads
here and needs no tracking backend.

The holdout is disclosed in exactly one place, ``research promote``. This projection therefore
withholds every out-of-sample column and returns only a closed public vocabulary per run kind.
"""
from __future__ import annotations

import sqlite3
from typing import Any

# Run kinds a strategy doc may summarize. ``gate`` rows carry OOS scalars and ``sweep_trial``
# rows are children of a sweep, so neither is a candidate.
_DOC_KINDS = ("backtest", "walk_forward", "sweep")
_PUBLIC_COLUMNS: dict[str, tuple[str, ...]] = {
    "backtest": ("sharpe_is", "sortino_is", "total_return_is", "max_drawdown_is", "ann_vol_is",
                 "cagr_is", "calmar_is", "n_obs_is"),
    "walk_forward": ("mean_window_sharpe", "std_window_sharpe", "min_window_sharpe",
                     "pct_positive_windows"),
    "sweep": ("mean_window_sharpe", "std_window_sharpe", "min_window_sharpe",
              "pct_positive_windows"),
}
_PROVENANCE = ("snapshot_id", "seed", "config_hash", "code_hash", "dependency_hash",
               "period_start", "period_end", "timeframe", "universe_name")


def latest_public_run_metrics(conn: sqlite3.Connection, strategy: str) -> dict[str, Any] | None:
    """The newest backtest, walk-forward or sweep run for ``strategy``, or None.

    Returns the shape ``algua.knowledge.sync.render_results_block`` renders: a typed
    ``runs:<id>`` reference, the reproduction provenance and in-sample metrics only.
    """
    placeholders = ",".join("?" * len(_DOC_KINDS))
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        f"SELECT * FROM runs WHERE strategy_name = ? AND kind IN ({placeholders}) "  # noqa: S608
        "ORDER BY created_at DESC, id DESC LIMIT 1", (strategy, *_DOC_KINDS)).fetchone()
    if row is None:
        return None
    kind = row["kind"]
    metrics = {col: row[col] for col in _PUBLIC_COLUMNS[kind] if row[col] is not None}
    out: dict[str, Any] = {"run_id": f"runs:{row['id']}", "kind": kind, "metrics": metrics}
    out.update({key: row[key] for key in _PROVENANCE})
    out["universe_mode"] = "pit" if row["universe_name"] else "static"
    return out
