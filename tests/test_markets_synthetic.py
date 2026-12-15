"""The shared layer end to end on invented minute files: S&P stitching, rolls, sessions, panel."""

import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from algua.cli.main import main
from algua.markets import daily, rolls
from algua.markets.minutes import read
from algua.markets.specs import RESEARCH
from algua.studies import opening_range, release_days
from algua.studies.reproduce import compare

HEADER = "ts_event,rtype,publisher_id,instrument_id,open,high,low,close,volume,symbol\n"
CT = ZoneInfo("America/Chicago")


def _csv(path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(
        f"{pd.Timestamp(ts).tz_convert('UTC'):%Y-%m-%dT%H:%M:%S}.000000000Z,33,1,{i},"
        f"{o},{h},{lo},{c},{v},X\n" for ts, i, o, h, lo, c, v in rows)
    path.write_text(HEADER + body)


def _ct(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=CT)


def _bar(ts, inst, price, volume=10):
    return (ts, inst, price, price, price, price, volume)


def test_sp500_labels_contracts_and_keeps_the_calendar_front(tmp_path):
    days = pd.bdate_range("2015-02-02", "2015-04-15").date
    old = [_bar(_ct(d, 10), 10, 2000.0) for d in days if d <= date(2015, 3, 11)]
    new = [_bar(_ct(d, 10, 1), 11, 2010.0) for d in days if d >= date(2015, 3, 10)]
    _csv(tmp_path / "markets-raw/ES/ES.v.0_ohlcv-1m_2015-01-01_2016-01-01.csv", old + new)
    _csv(tmp_path / "mes-raw/MESM9_2019-05-05_2019-06-13.csv",
         [_bar(_ct(date(2019, 5, 6), 10), 99, 2900.0)])
    bars, prints = rolls.sp500(tmp_path)
    assert set(prints) == {"ES", "MES"}
    assert dict(zip(bars["instrument_id"], bars["expiry"], strict=True)) == {
        10: date(2015, 3, 20), 11: date(2015, 6, 19), 99: date(2019, 6, 21)}
    front = rolls.calendar_front(bars)
    on = {d: set(g["instrument_id"]) for d, g in front.groupby("day")}
    assert on[date(2015, 3, 11)] == {10} and on[date(2015, 3, 12)] == {11}


def test_roll_with_no_incoming_close_leaves_a_gap_day():
    e1, e2 = date(2015, 3, 20), date(2015, 6, 19)
    prices = {e1: {date(2015, 3, 10): (1.0, 100.0), date(2015, 3, 11): (1.0, 101.0)},
              e2: {date(2015, 3, 12): (1.0, 110.0), date(2015, 3, 13): (1.0, 111.0)}}
    days, close, carry, roll, gaps = release_days.front_days(prices, RESEARCH)
    assert gaps == {2} and not roll.any()
    prices[e2][date(2015, 3, 11)] = (1.0, 109.0)
    days, close, carry, roll, gaps = release_days.front_days(prices, RESEARCH)
    assert gaps == set() and roll[1] and carry[1] == 109.0


def test_nq_sessions_keep_the_volume_front_and_need_the_opening_minutes(tmp_path):
    rows = []
    for k, d in enumerate([date(2020, 3, 2), date(2020, 3, 3), date(2020, 3, 4)]):
        for m in range(390):
            if (k == 1 and m == 3) or (k == 2 and m == 100):
                continue
            rows.append(_bar(_ct(d, 8, 30) + timedelta(minutes=m), 5, 9000.0 + m, 10))
        rows.append(_bar(_ct(d, 9), 6, 1.0, 1))  # a thin back month
    _csv(tmp_path / "markets-raw/NQ/NQ.v.0_ohlcv-1m_2020-01-01_2021-01-01.csv", rows)
    sessions, _ = opening_range.nq_sessions(tmp_path, RESEARCH, None)
    assert sorted(sessions) == [date(2020, 3, 2), date(2020, 3, 4)]
    filled = sessions[date(2020, 3, 4)]
    assert filled.shape == (390, 4) and filled[100, 3] == 9099.0


def test_panel_fills_holidays_and_starts_each_market_at_its_first_session(tmp_path):
    def session_bar(d: date, inst: int, price: float):
        return _bar(_ct(d, 10), inst, price)

    zn = [session_bar(date(2020, 3, d), 1, 100.0 + d) for d in (2, 3, 4)]
    cl = [session_bar(date(2020, 3, d), 2, 50.0 + d) for d in (3, 5)]
    _csv(tmp_path / "markets-raw/ZN/ZN.v.0_ohlcv-1m_2020-01-01_2021-01-01.csv", zn)
    _csv(tmp_path / "markets-raw/CL/CL.v.0_ohlcv-1m_2020-01-01_2021-01-01.csv", cl)
    frames, prints = daily.panel(tmp_path, ("ZN", "CL"))
    close = frames["close"]
    assert [str(i.date()) for i in close.index] == [
        "2020-03-02", "2020-03-03", "2020-03-04", "2020-03-05"]
    assert np.isnan(close["CL"].iloc[0]) and close["CL"].iloc[2] == close["CL"].iloc[1]
    assert close["ZN"].iloc[3] == close["ZN"].iloc[2]
    assert set(prints) == {"ZN", "CL"}


def test_es_and_mes_must_not_share_an_instrument_id(tmp_path):
    _csv(tmp_path / "markets-raw/ES/ES.v.0_ohlcv-1m_2019-01-01_2019-05-06.csv",
         [_bar(_ct(date(2019, 5, 3), 10), 7, 2900.0)])
    _csv(tmp_path / "mes-raw/MESM9_2019-05-05_2019-06-13.csv",
         [_bar(_ct(date(2019, 5, 6), 10), 7, 2901.0)])
    with pytest.raises(ValueError, match="instrument id"):
        daily.market(tmp_path, "ES")


def test_compare_reports_a_missing_value_as_moved():
    assert compare({"results": {}}, [(("results", "train", "t"), 1.0, 0.0005)]) == [
        {"value": "results/train/t", "recorded": 1.0, "now": None}]


def test_reproduce_rejects_an_unknown_study_name(tmp_path, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["study", "reproduce", "--raw-dir", str(tmp_path), "--only", "typo"])
    assert exit_info.value.code != 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False and "unknown study typo" in out["error"]


def test_label_raises_when_two_contracts_land_on_one_expiry():
    ts = pd.to_datetime(["2015-01-05", "2015-02-02", "2015-02-03", "2015-02-04"], utc=True)
    with pytest.raises(ValueError, match="two contracts"):
        rolls.label(pd.DataFrame({"ts": ts, "instrument_id": [7, 7, 8, 8]}))


def _session_rows(tmp_path, root: str, name: str, rows) -> None:
    _csv(tmp_path / f"markets-raw/{root}/{name}", rows)


@pytest.mark.parametrize("day", [date(2020, 1, 13), date(2020, 7, 13)], ids=["winter", "summer"])
def test_a_session_runs_from_17_00_to_16_00_chicago_in_both_seasons(tmp_path, day):
    prev = day - timedelta(days=1)
    _session_rows(tmp_path, "CL", "CL.v.0_ohlcv-1m_2020-01-01_2021-01-01.csv", [
        _bar(_ct(prev, 16, 59), 1, 50.0), _bar(_ct(prev, 17), 1, 51.0),
        _bar(_ct(day, 15, 59), 1, 52.0)])
    rows = daily.contract_sessions(read(tmp_path, "CL"))
    by_session = rows.set_index("session")["close"]
    assert by_session[pd.Timestamp(prev)] == 50.0
    assert by_session[pd.Timestamp(day)] == 52.0 and rows["open"].iloc[-1] == 51.0


def test_the_session_ending_on_the_sealed_date_is_dropped(tmp_path):
    _session_rows(tmp_path, "CL", "CL.v.0_ohlcv-1m_2024-01-01_2025-01-01.csv", [
        _bar(_ct(date(2024, 11, 25), 15), 1, 70.0),  # session 11-25: research
        _bar(_ct(date(2024, 11, 25), 17), 1, 71.0),  # session 11-26: sealed
        _bar(_ct(date(2024, 11, 25), 23), 1, 72.0)])
    rows = daily.contract_sessions(read(tmp_path, "CL"))
    assert list(rows["close"]) == [70.0]


def test_the_sp_daily_series_switches_to_mes_on_the_session_label(tmp_path):
    _csv(tmp_path / "markets-raw/ES/ES.v.0_ohlcv-1m_2019-01-01_2019-05-06.csv", [
        _bar(_ct(date(2019, 5, 3), 10), 1, 2900.0),
        _bar(_ct(date(2019, 5, 5), 18), 1, 2901.0)])  # session 05-06: ES is not used
    _csv(tmp_path / "mes-raw/MESM9_2019-05-05_2019-06-13.csv", [
        _bar(_ct(date(2019, 5, 5), 18), 99, 2905.0), _bar(_ct(date(2019, 5, 6), 10), 99, 2910.0)])
    out, prints = daily.market(tmp_path, "ES")
    assert set(prints) == {"ES", "MES"}
    assert [str(d.date()) for d in out.index] == ["2019-05-03", "2019-05-06"]
    assert bool(out["roll"].iloc[1]) and out["ret"].iloc[1] == pytest.approx(2910.0 / 2905.0 - 1)


def test_a_cutoff_before_mes_listed_reads_es_alone(tmp_path):
    _csv(tmp_path / "markets-raw/ES/ES.v.0_ohlcv-1m_2015-01-01_2016-01-01.csv",
         [_bar(_ct(date(2015, 2, d), 10), 10, 2000.0 + d) for d in (2, 3, 4)])
    # 18:00 CT on 05-05 opens the 05-06 session, which belongs to MES.
    _csv(tmp_path / "markets-raw/ES/ES.v.0_ohlcv-1m_2019-01-01_2019-05-06.csv",
         [_bar(_ct(date(2019, 5, 3), 10), 11, 2900.0), _bar(_ct(date(2019, 5, 5), 18), 11, 2901.0)])
    through = date(2019, 5, 6)  # there is no MES folder at all
    out, prints = daily.market(tmp_path, "ES", through)
    assert str(out.index[-1].date()) == "2019-05-03"
    assert len(out) == 4 and set(prints) == {"ES"}
    bars, prints = rolls.sp500(tmp_path, through)
    assert len(bars) == 5 and set(prints) == {"ES"}


def test_a_panel_needs_a_market(tmp_path):
    with pytest.raises(ValueError, match="at least one market"):
        daily.panel(tmp_path, ())


def test_best_days_removed_is_undefined_for_a_short_series():
    from algua.scoring.score import Daily, summary

    d = Daily.of([date(2020, 1, k) for k in range(1, 12)], np.linspace(-1, 1, 11) / 100,
                 np.zeros(11), np.ones(11, bool))
    assert summary(d)["best_days_removed_t"] is None


def test_a_roll_day_without_a_prior_close_is_marked_as_a_gap(tmp_path):
    _csv(tmp_path / "markets-raw/CL/CL.v.0_ohlcv-1m_2020-01-01_2021-01-01.csv", [
        _bar(_ct(date(2020, 3, 2), 10), 1, 50.0), _bar(_ct(date(2020, 3, 3), 10), 2, 52.0)])
    frames, _ = daily.panel(tmp_path, ("CL",))
    assert frames["roll"]["CL"].tolist() == [False, True]
    assert frames["roll_gap"]["CL"].tolist() == [False, True]
