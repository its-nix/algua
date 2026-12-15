import numpy as np
import pandas as pd
import pytest

from algua.lab import data
from algua.lab import evaluate as ev
from algua.lab.data import Panel


def _panel(n=400, name="etf_1d", drift=0.001, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2018-01-01", periods=n, freq="D", tz="UTC")
    rets = pd.DataFrame(rng.normal(drift, 0.01, (n, 2)), index=idx, columns=["SPY", "TLT"])
    close = 100 * (1 + rets).cumprod()
    frames = {k: close for k in ("open", "high", "low", "close")}
    return Panel(name, volume=close * 0 + 1e6, **frames)


def _momentum(panel, lookback):
    return np.sign(panel.close.pct_change(lookback))


def _peek(panel, lookback):
    return np.sign(panel.close.shift(-1) / panel.close - 1)  # uses tomorrow


def test_causality_detector_flags_look_ahead():
    p = _panel()
    good = ev.clean_weights(p, _momentum(p, 20))
    bad = ev.clean_weights(p, _peek(p, 20))
    assert ev.causal(p, _momentum, {"lookback": 20}, good)
    assert not ev.causal(p, _peek, {"lookback": 20}, bad)


def test_costs_charge_turnover_once_for_a_constant_position():
    p = _panel(n=50)
    w = ev.clean_weights(p, pd.DataFrame({"SPY": 1.0}, index=p.close.index))
    net = ev.net_returns(p, w, "close_to_close")
    gross = (w["SPY"] * (p.close["SPY"].shift(-1) / p.close["SPY"] - 1)).dropna()
    diff = (gross - net).round(10)
    first = int(w["SPY"].to_numpy().nonzero()[0][0])  # liquidity warm-up: 5 bars
    assert first == 4 and diff.iloc[first] == pytest.approx(3e-4)
    assert (diff.drop(diff.index[first]) == 0).all()


def test_gross_exposure_is_capped_at_one():
    p = _panel(n=10)
    w = ev.clean_weights(p, pd.DataFrame({"SPY": 3.0, "TLT": -1.0}, index=p.close.index))
    assert w.abs().sum(axis=1).max() == pytest.approx(1.0)


def test_pure_beta_does_not_beat_its_placebo():
    p = _panel(n=1500, drift=0.002)
    w = ev.clean_weights(p, pd.DataFrame({"SPY": 1.0}, index=p.close.index))
    observed = ev.train_gross_sharpe(p, w, "close_to_close")
    assert ev.placebo_p(p, w, "close_to_close", observed, seed=1) > 0.05


def test_neighbours_move_every_numeric_param():
    assert ev.neighbours({"n": 2, "x": 1.0, "flag": True}) == [
        {"n": 1, "x": 1.0, "flag": True}, {"n": 3, "x": 1.0, "flag": True},
        {"n": 2, "x": 0.8, "flag": True}, {"n": 2, "x": 1.2, "flag": True},
    ]


def test_crypto_load_stops_before_sealed_and_long_pays_funding(tmp_path, monkeypatch):
    monkeypatch.setenv("ALGUA_LAB_DIR", str(tmp_path))
    data._load_full.cache_clear()
    raw = tmp_path / "raw"
    raw.mkdir()
    ts = pd.date_range("2024-11-30 16:00", periods=12, freq="h", tz="UTC")
    pd.DataFrame({"ts": ts, "symbol": "BTCUSDT", "open": 100.0, "high": 101.0, "low": 99.0,
                  "close": 100.0, "quote_volume": 1e9, "taker_buy_quote": 0.5}).to_parquet(
        raw / "crypto_1h.parquet")
    funding_at = pd.Timestamp("2024-11-30 23:00:00.007", tz="UTC")  # jittered settlement
    pd.DataFrame({"ts": [funding_at], "symbol": "BTCUSDT", "rate": [0.001]}).to_parquet(
        raw / "funding.parquet")
    p = data.load("crypto_1h")
    assert p.close.index.max() < data.SEALED_START
    # paid by the position decided at the close of the 21:00 bar (held 22:00 -> 23:00)
    assert p.extra["funding"].loc[pd.Timestamp("2024-11-30 21:00", tz="UTC"), "BTCUSDT"] == 0.001
    w = ev.clean_weights(p, pd.DataFrame({"BTCUSDT": 1.0}, index=p.close.index))
    net = ev.net_returns(p, w, "close_to_close", cost_mult=0)
    assert net.loc[pd.Timestamp("2024-11-30 21:00", tz="UTC")] == pytest.approx(-0.001)
    assert len(data.load("crypto_1h", sealed=True).close) == 12
    data._load_full.cache_clear()


def test_last_train_row_does_not_earn_the_first_validation_return():
    idx = pd.DatetimeIndex(["2022-11-29", "2022-11-30", "2022-12-01", "2022-12-02"], tz="UTC")
    mask = ev.train_mask(idx)
    assert mask.tolist() == [True, False, False, False]
    assert ev.validation_mask(idx).tolist() == [False, False, True, True]


def test_daily_crypto_bars_take_open_and_close_from_the_right_hours(tmp_path, monkeypatch):
    monkeypatch.setenv("ALGUA_LAB_DIR", str(tmp_path))
    data._load_full.cache_clear()
    raw = tmp_path / "raw"
    raw.mkdir()
    ts = pd.date_range("2021-01-01", periods=48, freq="h", tz="UTC")
    rows = []
    for sym, base in (("BTCUSDT", 100.0), ("ETHUSDT", 10.0)):
        for i, t in enumerate(ts):
            rows.append({"ts": t, "symbol": sym, "open": base + i, "high": base + i + 0.5,
                         "low": base + i - 0.5, "close": base + i + 0.25, "quote_volume": 1.0,
                         "taker_buy_quote": 0.5})
    frame = pd.DataFrame(rows).sample(frac=1, random_state=3)  # shuffled input order
    frame.to_parquet(raw / "crypto_1h.parquet")
    pd.DataFrame({"ts": [ts[0]], "symbol": ["BTCUSDT"], "rate": [0.0]}).to_parquet(
        raw / "funding.parquet")
    p = data.load("crypto_1d")
    day1 = pd.Timestamp("2021-01-02", tz="UTC")
    assert p.open.loc[day1, "BTCUSDT"] == 124.0 and p.close.loc[day1, "BTCUSDT"] == 147.25
    assert p.open.loc[day1, "ETHUSDT"] == 34.0 and p.close.loc[day1, "ETHUSDT"] == 57.25
    data._load_full.cache_clear()


def test_research_store_on_disk_has_no_sealed_rows(tmp_path, monkeypatch):
    monkeypatch.setenv("ALGUA_LAB_DIR", str(tmp_path))
    idx = pd.date_range("2024-11-28", periods=6, freq="D")
    data._publish(pd.DataFrame({"x": range(6)}, index=idx), "fred.parquet")
    research = pd.read_parquet(tmp_path / "raw" / "research" / "fred.parquet")
    full = pd.read_parquet(tmp_path / "raw" / "full" / "fred.parquet")
    assert research.index.max() < data.SEALED_START.tz_localize(None) and len(full) == 6


def test_survivor_status_tightens_as_global_trials_grow():
    r = pd.Series(np.random.default_rng(4).normal(0.0006, 0.01, 2000))
    result = {"checks": {"other": True, ev.DSR_CHECK: True}, "dsr_inputs": ev.dsr_inputs(r)}
    assert ev.decide(result, 1)[0] == "survivor"
    assert ev.decide(result, 10_000)[0] == "rejected"


def test_illiquid_symbols_cannot_be_held():
    p = _panel(n=60)
    thin = p.volume.copy()
    thin["TLT"] = 10.0  # ~$1k a day
    p = Panel(p.name, p.open, p.high, p.low, p.close, thin)
    w = ev.clean_weights(p, pd.DataFrame({"SPY": 0.5, "TLT": 0.5}, index=p.close.index))
    assert (w["TLT"] == 0).all() and (w["SPY"].iloc[10:] == 0.5).all()


def test_code_hash_covers_imported_sleeves(tmp_path, monkeypatch):
    import types

    from algua.lab import runner

    plain = runner.discover()["etf_tsmom_12m"]
    combo = runner.discover()["port_slow_independent"]
    import hashlib
    import inspect

    assert runner._code_hash(plain) == hashlib.sha256(
        inspect.getsource(plain).encode()).hexdigest()[:16]  # unchanged for plain files
    before = runner._code_hash(combo)
    fake = types.ModuleType(runner.PACKAGE + ".cal_halloween")
    monkeypatch.setattr(inspect, "getsource",
                        lambda m, _o=inspect.getsource: "edited" if m is fake else _o(m))
    monkeypatch.setattr(combo, "cal_halloween", fake)
    assert runner._code_hash(combo) != before


def test_position_held_into_a_roll_pays_a_round_trip():
    idx = pd.date_range("2024-01-01", periods=12, freq="D", tz="UTC")
    close = pd.DataFrame({"ES": [100.0 + i for i in range(12)]}, index=idx)
    roll = pd.DataFrame({"ES": [i == 8 for i in range(12)]}, index=idx)
    panel = Panel("futures_1d", open=close, high=close, low=close, close=close,
                  volume=close * 0 + 1, extra={"roll": roll})
    w = ev.clean_weights(panel, pd.DataFrame({"ES": 1.0}, index=idx))
    net = ev.net_returns(panel, w, "close_to_close")
    gross = (close["ES"].shift(-1) / close["ES"] - 1).dropna() * w["ES"]
    diff = (gross - net).dropna().round(10)
    assert diff.iloc[7] == pytest.approx(2 * 3e-4)  # held from day 7's close through the roll
    assert (diff.drop(diff.index[[4, 7]]) == 0).all()  # 4: entry after the liquidity warm-up


@pytest.fixture
def fresh_lab_cache():
    data._load_full.cache_clear()
    yield
    data._load_full.cache_clear()


def test_the_futures_panel_is_stored_from_the_shared_reader(tmp_path, monkeypatch, fresh_lab_cache):
    raw = tmp_path / "raw"
    for root in (*data.FUTURES, "MES"):
        mes = root == "MES"
        folder = raw / "markets-raw" / root
        folder.mkdir(parents=True)
        day, name = ("2019-05-06", "MESM9_2019-05-05_2019-06-13") if mes else (
            "2019-05-03", f"{root}.v.0_ohlcv-1m_2019-01-01_2020-01-01")
        (folder / f"{name}.csv").write_text(
            "ts_event,instrument_id,open,high,low,close,volume\n"
            f"{day}T15:00:00.000000000Z,{2 if mes else 1},10,12,9,11,5\n")
    monkeypatch.setenv("ALGUA_FUTURES_RAW_DIR", str(raw))
    monkeypatch.setenv("ALGUA_LAB_DIR", str(tmp_path / "lab"))
    out = data.refresh_futures()
    assert set(out["data"]) == {*data.FUTURES, "MES"}  # a fingerprint per source
    assert out["markets"] == list(data.FUTURES) and out["futures_sessions"] == 2
    panel = data.load("futures_1d")
    assert panel.close["GC"].tolist() == [11.0, 11.0]  # carried over the missing session
    assert panel.extra["roll"]["ES"].tolist() == [False, True]  # ES hands over to MES
