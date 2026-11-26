"""Trusted H4 fixture harness. Inputs are generated here; no external data paths."""

import argparse
import asyncio
import hashlib
import json
import random
import sqlite3
from datetime import date, datetime, time, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from algua.futures.continuation import CT, SEED, evaluate, wire
from algua.futures.market import MarketSession, MESContract
from algua.futures.prices import PartitionDates, PriceFixture, import_fixture
from algua.futures.workers import submit_research

SPLIT = PartitionDates(date(2023, 1, 1), date(2024, 1, 1), date(2025, 1, 1), date(2027, 1, 1))
DAYS = tuple(date(y, m, d) for y in (2023, 2024) for m in (1, 4, 7, 10) for d in (10, 11))


def fixture(root: Path, day: date) -> PriceFixture:
    if SPLIT.partition(day) not in ("train", "validation"):
        raise ValueError("research-only generator")
    # Invent a schedule and outright for these dates, including non-exchange days.
    month = ((day.month - 1) // 3 + 1) * 3
    symbol = "HMUZ"[month // 3 - 1]
    contract = MESContract(
        f"MES{symbol}{day.year}", date(day.year, month, 20), date(day.year, month, 15)
    )
    opening = datetime.combine(day, time(8, 30), CT)
    session = MarketSession(day, opening, datetime.combine(day, time(15), CT), contract)
    data = [
        "secType,symbol,exchange,currency,lastTradeDateOrContractMonth,conId,whatToShow,"
        "barSizeSetting,date,open,high,low,close,volume"
    ]
    rng = random.Random(f"{SEED}/{day}")
    tick = 24000
    for i in range(390):
        close = tick + rng.randint(-8, 8)
        hi, lo = max(tick, close) + rng.randrange(5), min(tick, close) - rng.randrange(5)
        ts = int((opening + timedelta(minutes=i)).timestamp())
        data.append(
            f"FUT,MES,CME,USD,{contract.expiry:%Y%m%d},123,TRADES,1 min,{ts},"
            f"{tick / 4},{hi / 4},{lo / 4},{close / 4},20"
        )
        tick = close
    path = root / "synthetic.csv"
    path.write_text("\n".join(data) + "\n")
    return import_fixture(root / "h2", path, "ibkr", session, contract, session.closes_at, SPLIT)


async def smoke(image: str) -> dict[str, object]:
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        rows = evaluate([fixture(root, d) for d in DAYS], SPLIT)
        program = Path(__file__).with_name("futures_continuation_submit.py")
        mailbox = root / "mailbox.sqlite"
        for row in [*rows, rows[0]]:
            path = root / "input"
            path.write_bytes(wire(row))
            await submit_research(image, program, path, mailbox, timeout=30)
        with sqlite3.connect(mailbox) as conn:
            stored = dict(conn.execute("SELECT digest, payload FROM submissions"))
        expected = {hashlib.sha256(wire(row)).hexdigest(): wire(row) for row in rows}
        if stored != expected:
            raise RuntimeError("synthetic mailbox differs after retry")
        return dict(
            evidence="synthetic_research_only",
            real_performance="unmeasured",
            submitted_rows=len(rows),
            batch_sha256=hashlib.sha256(wire(rows)).hexdigest(),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, help="Pinned local B3 test image ID")
    print(json.dumps(asyncio.run(smoke(parser.parse_args().image))))
