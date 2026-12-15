from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from algua.data.mes_history import import_mes_history
from algua.data.store import DataStore
from algua.futures.continuation_real import LONG_SPLIT, SPLIT, load_sessions
from algua.futures.overnight_context import load_overnight

CT = ZoneInfo("America/Chicago")


def _row(stamp: datetime, price: float, volume: int) -> str:
    o, h, lo = f"{price:.2f}", f"{price + 2:.2f}", f"{price - 2:.2f}"
    return f"{stamp.isoformat()},33,1,1,{o},{h},{lo},{o},{volume},MESZ3"


HEADER = "ts_event,rtype,publisher_id,instrument_id,open,high,low,close,volume,symbol\n"
TRAIN = (date(2023, 11, 21), date(2023, 11, 22))
VALIDATION = (date(2023, 11, 28), date(2023, 11, 29))
INCOMPLETE = date(2023, 11, 30)


def _cash_rows(day: date, drop_minute: int | None = None) -> str:
    start = datetime.combine(day, time(8, 30), CT)
    rows = []
    for i in range(390):
        if i == drop_minute:
            continue
        price = 4500 + (i // 30) * 1.0  # steady drift up: triggers long continuation
        rows.append(_row(start + timedelta(minutes=i), price, 5))
    # Overnight bar on the same Chicago date must not count as cash.
    rows.append(_row(datetime.combine(day, time(3), CT), 4500, 1))
    return "\n".join(sorted(rows)) + "\n"


def _store(tmp_path):
    body = "".join(_cash_rows(d) for d in (*TRAIN, *VALIDATION)) + _cash_rows(INCOMPLETE, 100)
    # A Sunday open belongs to no cash session.
    body += _row(datetime(2023, 11, 26, 17, 0, tzinfo=CT), 4500, 1) + "\n"
    lines = sorted(body.splitlines(), key=lambda r: datetime.fromisoformat(r.split(",")[0]))
    path = tmp_path / "mesz3.csv"
    path.write_text(HEADER + "\n".join(lines) + "\n")
    store = DataStore(tmp_path / "store")
    import_mes_history(store, path, "2023-12", "2023-12-01T00:00:00Z")
    return store


def test_loads_complete_cash_sessions_and_counts_incomplete(tmp_path):
    sessions, skipped = load_sessions(_store(tmp_path))
    assert sorted(sessions) == [*TRAIN, *VALIDATION]
    assert dict(skipped) == {"incomplete_cash_session": 1}
    bars = sessions[TRAIN[0]]
    assert len(bars) == 390 and bars[0].contract.symbol == "MESZ2023"
    assert bars[-1].end.astimezone(CT).time() == time(15)


def test_the_idea_engines_loaders_never_read_past_the_sealed_start(tmp_path):
    """The store holds sealed sessions here; research must load none of them."""
    days = [date(2024, 11, 22), date(2024, 11, 25), date(2024, 11, 26), date(2024, 11, 27)]
    rows = []
    for k, day in enumerate(days):
        open_ = datetime.combine(day, time(8, 30), CT)
        rows += [_row(open_ - timedelta(hours=5), 5900 + k, 7)]
        rows += [_row(open_ + timedelta(minutes=i), 5900 + k, 5) for i in range(390)]
        rows += [_row(open_ + timedelta(hours=9), 5900 + k, 3)]  # 17:30 CT: the next session
    path = tmp_path / "mesz4.csv"
    path.write_text(HEADER + "\n".join(rows).replace("MESZ3", "MESZ4") + "\n")
    store = DataStore(tmp_path / "store")
    import_mes_history(store, path, "2024-12", "2024-12-01T00:00:00Z")
    sealed = datetime.combine(date(2024, 11, 26), time(0), CT)
    for split in (SPLIT, LONG_SPLIT):
        sessions, _ = load_sessions(store, split)
        assert sorted(sessions) == days[:2]
        assert all(b.end <= sealed for bars in sessions.values() for b in bars)
        night = load_overnight(store, sessions, split)
        assert set(night) == set(days[:2])
        assert all(n.bars and all(b.start < sealed for b in n.bars) for n in night.values())
