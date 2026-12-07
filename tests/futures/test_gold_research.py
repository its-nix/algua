from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from algua.futures import gold_research as g
from algua.futures.price_partitions import PartitionDates

CT = ZoneInfo("America/Chicago")
SPLIT = PartitionDates(date(2024, 1, 2), date(2024, 1, 5), date(2024, 1, 7), date(2024, 1, 9))
HEADER = "ts_event,rtype,publisher_id,instrument_id,open,high,low,close,volume,symbol\n"


def _rows(day: date, us_minutes: int = 480, drift: float = 0.1) -> list[str]:
    rows = []
    for minute in [g._SIGNAL, *range(g._DECISION, g._DECISION + 1 + us_minutes)]:
        start = datetime.combine(day, time(0), CT) + timedelta(minutes=minute)
        price = 2000 + (minute - g._SIGNAL) * drift
        stamp = start.astimezone(UTC).isoformat()
        rows.append(
            f"{stamp},33,1,7,{price:.1f},{price + 0.5:.1f},{price - 0.5:.1f},{price:.1f},3,GC.v.0"
        )
    return rows


def _raw(tmp_path):
    rows = []
    for offset in range(8):  # Jan 2..9; Jan 3 is short, Jan 7+ is sealed
        day = date(2024, 1, 2) + timedelta(days=offset)
        rows += _rows(day, us_minutes=100 if offset == 1 else 480)
    (tmp_path / "GC.v.0_ohlcv-1m_2024-01-01_2025-01-01.csv").write_text(HEADER + "\n".join(rows))
    (tmp_path / "GC.v.0_ohlcv-1m_2026-01-01_2026-11-27.csv").write_text("not read")
    bbo = "ts_recv,bid_px_00,ask_px_00\n" + "".join(
        f"{datetime(2024, 1, 2, 15, m, tzinfo=UTC).isoformat()},2000.0,2000.1\n" for m in range(5)
    )
    (tmp_path / "MGC.v.0_bbo-1m_2024-01-01_2024-02-01.csv").write_text(bbo)
    return tmp_path


def test_load_skips_short_and_sealed_days_and_never_opens_sealed_files(tmp_path):
    days, skipped = g.load(_raw(tmp_path), SPLIT)
    assert sorted(days) == [date(2024, 1, d) for d in (2, 4, 5, 6)]
    assert skipped == {"short_us_session": 1}
    signal, entry, bars = days[date(2024, 1, 2)]
    assert signal == 300 and entry == 20300 and len(bars) == 480  # +$30 over 300 minutes


def test_simulate_long_target_stop_and_timed_exit():
    bars = ((420, 100, 101, 99, 100), (421, 100, 106, 100, 105))
    assert g.simulate(bars, 1, 100, 5, 5) == ("target", 5)
    falling = ((420, 100, 101, 99, 100), (421, 99, 99, 90, 91))
    assert g.simulate(falling, 1, 100, 5, 50) == ("stop", -6)
    flat = ((420, 100, 101, 99, 100), (g._TIMED, 102, 102, 102, 102))
    assert g.simulate(flat, 1, 100, 5, 50) == ("force_flat", 1)
    assert g.simulate(((420, 100, 100, 100, 100),), 1, 100, 5, 5) == ("expired", None)
    assert g._net(5, stressed=True) == 5 * 100 - 200 - 200


def test_checks_refuse_scoring_when_stop_is_noise(tmp_path):
    raw = _raw(tmp_path)
    days, _ = g.load(raw, SPLIT)
    gate = g.checks(raw, days, SPLIT)
    assert gate["spread"]["pass"] and gate["spread"]["mgc_median_spread_ticks"] == 1
    # The steady drift spans ~$48 of US session: far wider than 4 x the 50-tick stop.
    assert gate["risk_band"]["validation_median_us_range_ticks"] > 400
    assert not gate["risk_band"]["pass"]


def test_score_trades_the_european_direction(tmp_path):
    days, _ = g.load(_raw(tmp_path), SPLIT)
    report = g.score(days, {"lookback": 1, "k_pct": 100, "stop": 50, "target": 150}, SPLIT)
    train = report["train"]
    assert train["sessions"] == 1 and train["trades"] == 1
    assert train["outcomes"] == {"target": 1}
    assert train["net_usd"] == 150 - 2 - 2
