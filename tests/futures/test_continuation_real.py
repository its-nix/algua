from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from algua.data.mes_history import import_mes_history
from algua.data.store import DataStore
from algua.futures.continuation_real import evaluate_real, load_sessions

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


def test_scores_both_partitions_with_neighbours(tmp_path):
    sessions, _ = load_sessions(_store(tmp_path))
    rows = evaluate_real(sessions)
    assert len(rows) == 2
    for row in rows:
        for part in ("train", "validation"):
            report = row["partitions"][part]
            assert report["sessions"] == 2
            assert report["trades"] > 0
            assert len(report["neighbours_net_usd"]) >= 6


def test_intraday_ideas_score_every_idea_on_both_partitions(tmp_path):
    from algua.futures.continuation_real import SPLIT
    from algua.futures.intraday_ideas import IDEAS, evaluate_ideas

    sessions, _ = load_sessions(_store(tmp_path))
    result = evaluate_ideas(sessions, SPLIT)
    assert set(result["ideas"]) == set(IDEAS)
    assert result["variants_scored"] == sum(1 + 2 * len(p) for _, p, _ in IDEAS.values())
    breakout = result["ideas"]["opening_range_breakout"]["partitions"]["train"]
    assert breakout["sessions"] == 2 and breakout["trades"] > 0  # steady drift breaks the range
