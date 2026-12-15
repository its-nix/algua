"""Cash sessions for the idea engine and the blind judge, from the fingerprinted MES store.

Sessions are the 08:30-15:00 Chicago cash hours of the front contract (by roll date). A day
missing any of its 390 minutes (early close, no-trade minute) is skipped and counted. Reads stop
at ``split.sealed_start``: the sealed start for research, the end of the exam for the judge, which
runs as its own user on its own store. Studies on the shared layer use ``algua.markets`` instead.
"""

from collections import Counter
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from algua.data.es_proxy_history import ES_PROXY_NORMALIZATION, MES_FIRST_SESSION
from algua.data.models import Dataset
from algua.data.store import DataStore
from algua.futures.continuation import CT, SEED, digest
from algua.futures.history_crosswalk import _contracts
from algua.futures.market import MarketSession, MESContract, MinuteBar
from algua.futures.price_partitions import PartitionDates

SPLIT = PartitionDates(date(2019, 5, 6), date(2023, 11, 26), date(2024, 11, 26), date(2026, 11, 26))
# The same validation and sealed years with train reaching back to 2010 through ES proxy minutes.
LONG_SPLIT = PartitionDates(
    date(2010, 6, 6), date(2023, 11, 26), date(2024, 11, 26), date(2026, 11, 26)
)
_MES_NORMALIZATION = "mes-ohlcv-1m/v1"
_CASH_MINUTES = 390
_SOURCE = "databento/GLBX.MDP3"
_OHLC = ("open", "high", "low", "close")


def _front(contracts: list[MESContract], day: date) -> MESContract | None:
    return next((c for c in contracts if day < c.roll_date), None)


def snapshot_era(record) -> str | None:
    """``mes`` for dated MES snapshots, ``es_proxy`` for pre-MES ES stand-ins, else None."""
    norm = (record.metadata.source_metadata or {}).get("normalization")
    return {_MES_NORMALIZATION: "mes", ES_PROXY_NORMALIZATION: "es_proxy"}.get(str(norm))


def in_era(era: str | None, day: date) -> bool:
    """ES proxy minutes cover only the days before MES first traded; MES covers the rest."""
    return (day < MES_FIRST_SESSION) if era == "es_proxy" else day >= MES_FIRST_SESSION


def proxy_contract(record) -> MESContract:
    meta = record.metadata.source_metadata or {}
    return MESContract(
        record.symbols[0], date.fromisoformat(meta["expiry"]), date.fromisoformat(meta["roll_date"])
    )


def load_sessions(store: DataStore, split: PartitionDates = SPLIT) -> tuple[dict, Counter]:
    """Complete front-contract cash sessions before the sealed start, keyed by trade date."""
    records = [r for r in store.list_snapshots(Dataset.BARS) if snapshot_era(r) is not None]
    proxies = {r.symbols[0]: proxy_contract(r) for r in records if snapshot_era(r) == "es_proxy"}
    contracts = {c.symbol: c for c in _contracts()}
    ordered = sorted({**proxies, **contracts}.values(), key=lambda c: c.roll_date)
    cutoff = datetime.combine(split.sealed_start, time(0), CT).astimezone(UTC)
    sessions: dict[date, tuple[MinuteBar, ...]] = {}
    skipped: Counter[str] = Counter()
    for record in records:
        symbol = record.symbols[0]
        era = snapshot_era(record)
        contract = proxies[symbol] if era == "es_proxy" else contracts.get(symbol)
        if contract is None:
            skipped["unknown_contract"] += 1
            continue
        frame = store.read_bars(record.snapshot_id, end=cutoff)
        frame = frame.reset_index().rename(columns={"timestamp": "ts"})
        frame["ct"] = frame["ts"].dt.tz_convert(CT)
        for day, rows in frame.groupby(frame["ct"].dt.date):
            if not split.train_start <= day < split.sealed_start:
                continue
            if not in_era(era, day) or _front(ordered, day) != contract:
                continue
            clock = rows["ct"].dt.time
            cash = rows[(clock >= time(8, 30)) & (clock < time(15))]
            if cash.empty:  # Sunday open or exchange holiday: no cash session
                continue
            if len(cash) != _CASH_MINUTES or (cash["volume"] <= 0).any():
                skipped["incomplete_cash_session"] += 1
                continue
            session = MarketSession(
                day,
                datetime.combine(day - timedelta(days=1), time(17), CT),
                datetime.combine(day, time(16), CT),
                contract,
            )
            bars = []
            for row in cash.itertuples():
                start = row.ts.to_pydatetime()
                end = start + timedelta(minutes=1)
                o, h, lo, c = (Decimal(str(getattr(row, k))) for k in _OHLC)
                volume = int(row.volume)
                bar = MinuteBar(session, contract, start, end, _SOURCE, end, o, h, lo, c, volume)
                bars.append(bar)
            sessions[day] = tuple(bars)
    return sessions, skipped


def _peers(days: list[date]) -> dict[date, date]:
    ordered = sorted(days, key=lambda d: digest([SEED, d.isoformat()]))
    return dict(zip(ordered, ordered[1:] + ordered[:1], strict=True))
