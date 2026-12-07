"""Persist unexplained account quantities until attributed executions explain them."""

from __future__ import annotations

import sqlite3
from collections import Counter


def reconcile_positions(
    db: sqlite3.Connection, observed: dict[int, int], attributed: Counter[int], problems: set[str]
) -> None:
    for contract in observed.keys() | attributed.keys():
        quantity = observed.get(contract, 0)
        if quantity == attributed[contract]:
            continue
        # Only later evidence may explain this observation. An older visit to the
        # same quantity (especially flat) cannot explain a new discrepancy.
        db.execute(
            "INSERT OR IGNORE INTO position_gaps SELECT ?,?,coalesce(max(sequence),-1) "
            "FROM fills JOIN legs USING(ref) WHERE contract=?",
            (contract, quantity, contract),
        )
        problems.add("account position mismatch")

    if not problems:
        # A missing position row can also be reconciled by its positive return:
        # the full snapshot now reports the open quantity backed by journal fills.
        db.executemany(
            "DELETE FROM position_gaps WHERE contract=? AND quantity=0",
            ((contract,) for contract, quantity in observed.items() if quantity),
        )
        # Each fill is already correlated to a journal leg and its terminal order.
        # A delayed entry/exit pair can explain a transient position even when
        # the latest snapshot is flat. Require the exact signed quantity on its path.
        db.execute("""
            WITH path AS (
                SELECT contract, sequence, sum(side) OVER
                    (PARTITION BY contract ORDER BY sequence) AS quantity
                FROM fills JOIN legs USING(ref)
            )
            DELETE FROM position_gaps AS gap WHERE EXISTS (
                SELECT 1 FROM path WHERE contract=gap.contract
                AND sequence>gap.after_seq AND quantity=gap.quantity
            )
        """)
    for contract, quantity in db.execute("SELECT DISTINCT contract,quantity FROM position_gaps"):
        problems.add(f"unexplained account position {contract} ({quantity})")
