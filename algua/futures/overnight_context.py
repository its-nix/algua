"""Overnight (Globex) context for intraday idea rules: what traded since the prior cash close.

A rule sees ``ctx.overnight``: the same front contract's trading between the prior cash close and
this session's 08:30 CT open, as half-hour OHLCV buckets in ticks. Window: from 15:00 CT on the
contract's most recent earlier date with cash-hours trading (so a Monday window starts Friday 15:00
and includes the Sunday 17:00 reopen; an exchange holiday's partial session falls inside it) up to,
not including, the 08:30 CT minute. The window never reaches back more than four days. Every bucket
ends by 08:30 CT, before the first cash bar closes, so a rule can read it from bar 0 onward without
look-ahead. A half-hour with no trade is absent; ``None`` means the contract printed nothing
overnight. Sealed years are never read (the same cutoff as ``load_sessions``).
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

import numpy as np

from algua.data.models import Dataset
from algua.futures.continuation import CT
from algua.futures.continuation_real import SPLIT, in_era, snapshot_era
from algua.futures.price_partitions import PartitionDates

_TICK = 0.25
_LOOKBACK = timedelta(days=4)
_HALF_HOUR_NS = 30 * 60 * 10**9


@dataclass(frozen=True)
class HalfHour:
    start: datetime  # bucket start, Chicago time (aligned to :00 or :30)
    open: int  # ticks
    high: int
    low: int
    close: int
    volume: int


@dataclass(frozen=True)
class Overnight:
    bars: tuple[HalfHour, ...]  # oldest first

    @property
    def open(self) -> int:
        return self.bars[0].open

    @property
    def high(self) -> int:
        return max(b.high for b in self.bars)

    @property
    def low(self) -> int:
        return min(b.low for b in self.bars)

    @property
    def close(self) -> int:  # last overnight trade before 08:30 CT
        return self.bars[-1].close

    @property
    def volume(self) -> int:
        return sum(b.volume for b in self.bars)


def _ticks(x: float) -> int:
    return int(round(x / _TICK))


def window(ns: np.ndarray, cash: np.ndarray, day: date) -> tuple[int, int]:
    """Row slice [lo, hi) of the overnight window for ``day`` (ns sorted, UTC epoch ns)."""
    open_ns = _ns(datetime.combine(day, time(8, 30), CT))
    hi = int(np.searchsorted(ns, open_ns, side="left"))
    floor = _ns(datetime.combine(day, time(8, 30), CT) - _LOOKBACK)
    start = floor
    earlier = np.flatnonzero(cash[:hi])
    if earlier.size:
        prev = datetime.fromtimestamp(ns[earlier[-1]] / 1e9, UTC).astimezone(CT).date()
        start = max(floor, _ns(datetime.combine(prev, time(15), CT)))
    return int(np.searchsorted(ns, start, side="left")), hi


def buckets(ns: np.ndarray, ohlcv: np.ndarray) -> Overnight | None:
    """Half-hour OHLCV buckets (ticks) from minute rows already restricted to one window."""
    if not len(ns):
        return None
    key = ns - ns % _HALF_HOUR_NS  # Chicago offsets are whole hours, so UTC half-hours align
    out = []
    for k in np.unique(key):
        m = key == k
        o, h, lo, c, v = ohlcv[m].T
        out.append(HalfHour(datetime.fromtimestamp(int(k) / 1e9, UTC).astimezone(CT),
                            _ticks(o[0]), _ticks(h.max()), _ticks(lo.min()), _ticks(c[-1]),
                            int(v.sum())))
    return Overnight(tuple(out))


def _ns(stamp: datetime) -> int:
    return int(stamp.astimezone(UTC).timestamp()) * 10**9


def load_overnight(store, sessions: dict, split: PartitionDates = SPLIT) -> dict[date, Overnight]:
    """Overnight context for every loaded cash session (days with no overnight trade omitted)."""
    by_symbol: dict[str, list[date]] = {}
    for day, bars in sessions.items():
        by_symbol.setdefault(bars[0].contract.symbol, []).append(day)
    cutoff = datetime.combine(split.sealed_start, time(0), CT).astimezone(UTC)
    out: dict[date, Overnight] = {}
    for record in store.list_snapshots(Dataset.BARS):
        era = snapshot_era(record)
        if era is None:
            continue
        days = [d for d in by_symbol.get(record.symbols[0], []) if in_era(era, d)]
        if not days:
            continue
        frame = store.read_bars(record.snapshot_id, end=cutoff).sort_index()
        stamps = frame.index.tz_convert(UTC)
        ns = stamps.asi8
        clock = stamps.tz_convert(CT)
        minutes = clock.hour * 60 + clock.minute
        cash = np.asarray((minutes >= 8 * 60 + 30) & (minutes < 15 * 60))
        ohlcv = frame[["open", "high", "low", "close", "volume"]].to_numpy(dtype=float)
        for day in days:
            lo, hi = window(ns, cash, day)
            got = buckets(ns[lo:hi], ohlcv[lo:hi])
            if got is not None:
                out[day] = got
    return out


def synthetic(bars, seed: int) -> Overnight:
    """An invented overnight ending at the first cash open (for ``idea-check`` only)."""
    import random

    rng = random.Random(seed)
    day = bars[0].session.trade_date
    first = _ticks(float(bars[0].open))
    start = datetime.combine(day - timedelta(days=1), time(17), CT)
    path = [first]
    for _ in range(31):
        path.append(path[-1] + rng.randint(-8, 8))
    path.reverse()  # the walk ends at the cash open
    out = []
    for i in range(31):
        o, c = path[i], path[i + 1]
        out.append(HalfHour(start + timedelta(minutes=30 * i), o, max(o, c) + rng.randint(0, 4),
                            min(o, c) - rng.randint(0, 4), c, rng.randint(100, 3000)))
    return Overnight(tuple(out))
