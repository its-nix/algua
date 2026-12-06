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
    return Panel(name, volume=close * 0 + 1, **frames)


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
    gross = (p.close["SPY"].shift(-1) / p.close["SPY"] - 1).dropna()
    diff = (gross - net).round(10)
    assert diff.iloc[0] == pytest.approx(3e-4) and (diff.iloc[1:] == 0).all()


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
    ts = pd.date_range("2024-11-30 20:00", periods=8, freq="h", tz="UTC")
    pd.DataFrame({"ts": ts, "symbol": "BTCUSDT", "open": 100.0, "high": 101.0, "low": 99.0,
                  "close": 100.0, "quote_volume": 1.0, "taker_buy_quote": 0.5}).to_parquet(
        raw / "crypto_1h.parquet")
    funding_at = pd.Timestamp("2024-11-30 23:00", tz="UTC")
    pd.DataFrame({"ts": [funding_at], "symbol": "BTCUSDT", "rate": [0.001]}).to_parquet(
        raw / "funding.parquet")
    p = data.load("crypto_1h")
    assert p.close.index.max() < data.SEALED_START
    # paid by the position decided at the close of the 21:00 bar (held 22:00 -> 23:00)
    assert p.extra["funding"].loc[pd.Timestamp("2024-11-30 21:00", tz="UTC"), "BTCUSDT"] == 0.001
    w = ev.clean_weights(p, pd.DataFrame({"BTCUSDT": 1.0}, index=p.close.index))
    net = ev.net_returns(p, w, "close_to_close", cost_mult=0)
    assert net.loc[pd.Timestamp("2024-11-30 21:00", tz="UTC")] == pytest.approx(-0.001)
    assert len(data.load("crypto_1h", sealed=True).close) == 8
    data._load_full.cache_clear()
