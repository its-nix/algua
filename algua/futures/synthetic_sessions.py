"""Invented MES cash sessions (a random walk) for testing rules without licensed data."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from algua.futures.market import MarketSession, MESContract, MinuteBar

_CT = ZoneInfo("America/Chicago")
_CONTRACT = MESContract("MESH2025", date(2025, 3, 21), date(2025, 3, 13))


def synthetic_sessions(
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
