from datetime import date, timedelta

import numpy as np
import pytest

from algua.futures import orb_reproduction as orb
from algua.futures.price_partitions import PartitionDates

SPEC = orb.SPECS["NQ"]


def session(first, path, n=30):
    """First five minutes from ``first`` (open, high, low, close), then flat bars along ``path``."""
    o, h, low, c = first
    bars = [[o, h, low, c]] * orb.FIRST
    bars[0] = [o, h, low, o]
    bars[-1] = [o, h, low, c]
    prices = list(path) + [path[-1]] * (n - len(path))
    bars += [[p, p, p, p] for p in prices]
    return np.asarray(bars, float)


def test_green_candle_goes_long_and_hits_the_target():
    bars = session((100, 102, 99, 101), [101, 105, 131])
    tr = orb.trade(bars)
    assert tr == orb.Trade(1, 101.0, 121.0, 2.0, False)  # risk 101-99, target 10R


def test_red_candle_goes_short_and_stops_at_the_high():
    tr = orb.trade(session((100, 101, 97, 98), [98, 99, 102]))
    assert tr.side == -1 and tr.stopped and tr.exit == 101.0 and tr.risk == 3.0


def test_a_minute_touching_stop_and_target_counts_as_the_stop():
    bars = session((100, 102, 99, 101), [101])
    bars[orb.FIRST + 1] = [101, 200, 50, 101]
    assert orb.trade(bars).stopped


def test_no_hit_exits_at_the_last_close():
    tr = orb.trade(session((100, 102, 99, 101), [101, 103, 104]))
    assert not tr.stopped and tr.exit == 104.0


def test_flat_candle_and_entry_beyond_the_stop_do_not_trade():
    assert orb.trade(session((100, 102, 99, 100), [100])) is None
    assert orb.trade(session((100, 102, 99, 101), [98])) is None  # opens below the long stop


def test_coin_side_moves_the_stop_to_the_matching_end():
    tr = orb.trade(session((100, 102, 99, 101), [101, 100]), side=-1)
    assert tr.side == -1 and tr.risk == 1.0  # stop at the 102 high


def test_a_stopped_trade_pays_two_sides_and_one_extra_tick():
    bars = [session((100, 102, 99, 101), [101, 99])]
    run = orb.simulate(bars, SPEC)
    cost = 2 * (SPEC.fee / SPEC.point + SPEC.tick) + SPEC.tick
    assert run["net"][0] == pytest.approx((-2.0 - cost) / 101.0)
    assert run["gross"][0] == pytest.approx(-2.0 / 101.0)


@pytest.mark.parametrize(("t", "val", "coin", "out"), [
    (2.8, 0.1, 0.01, "clears_screen"), (2.8, 0.1, 0.2, "near_miss"),
    (2.0, 0.1, 0.0, "near_miss"), (2.8, -0.1, 0.0, "fail"), (1.0, 0.1, 0.0, "fail"),
])
def test_decision_rule(t, val, coin, out):
    assert orb.verdict(t, val, coin) == out


def test_report_on_synthetic_sessions():
    rng = np.random.default_rng(1)
    start = date(2018, 1, 1)
    sessions = {}
    for k in range(400):
        moves = rng.normal(0, 0.5, 60).cumsum() + 100
        sessions[start + timedelta(days=k)] = session((100, 101, 99, 100.5 + rng.choice([-1, 1])),
                                                       moves)
    split = PartitionDates(start, date(2018, 10, 1), date(2019, 6, 1), date(2020, 1, 1))
    out = orb.report(sessions, SPEC, split, coins=5)
    assert out["train"]["sessions"] + out["validation"]["sessions"] == 400
    assert 0 <= out["coin_share_reaching_train_t"] <= 1
    assert out["verdict"] in {"clears_screen", "near_miss", "fail"}


def test_load_nq_picks_the_front_and_skips_sealed_files(tmp_path):
    folder = tmp_path / "markets-raw" / "NQ"
    folder.mkdir(parents=True)
    rows = ["ts_event,rtype,publisher_id,instrument_id,open,high,low,close,volume,symbol"]
    # 2015-01-05 08:30 CT is 14:30 UTC. Contract 1 trades more than contract 2.
    for m in range(390):
        ts = f"2015-01-05T{14 + (30 + m) // 60:02d}:{(30 + m) % 60:02d}:00.000000000Z"
        rows.append(f"{ts},33,1,1,10,11,9,10.5,100,NQH5")
        if m < 10:
            rows.append(f"{ts},33,1,2,20,21,19,20.5,1,NQM5")
    (folder / "NQ.v.0_ohlcv-1m_2015-01-01_2016-01-01.csv").write_text("\n".join(rows))
    (folder / "NQ.v.0_ohlcv-1m_2024-11-26_2025-01-01.csv").write_text("not,read\n")
    out = orb.load_nq(tmp_path)
    assert list(out) == [date(2015, 1, 5)]
    assert out[date(2015, 1, 5)].shape == (390, 4) and out[date(2015, 1, 5)][0, 0] == 10
