"""Same-minute prices of the other owned futures markets during the MES cash session.

Rules see ``ctx.markets[symbol]`` for ZN, CL, 6E, 6J, GC, HG and NG: a ``MarketPath`` whose
``closes[i]`` is that market's last trade in the minute that starts at 08:30 + i CT, the same minute
as MES bar ``i``. Like ``bars``, the whole session is passed and a rule may read only indexes up to
its decision bar. The front contract is the one with the most cash-window volume that day; a minute
with no trade carries the last price forward, starting from the contract's last trade before 08:30
(``prior_close``). ``prev_cash_close`` is the same contract's last cash-window trade on its previous
trading day. A market that did not trade that day is absent.

``build`` reads the owned Databento minute files (``<raw>/markets-raw/<M>/<M>.v.0_ohlcv-1m_*.csv``),
drops every row at or after ``through`` (research builds stop at the sealed start, 2024-11-26; the
blind judge builds its own copy) and writes one parquet cache under the store. ``load`` re-applies
the cutoff, so a cache built further cannot leak into research.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

MARKETS = ("ZN", "CL", "6E", "6J", "GC", "HG", "NG")
CASH = 390
_CT = "America/Chicago"
_COLS = ["ts_event", "instrument_id", "close", "volume"]


@dataclass(frozen=True)
class MarketPath:
    closes: tuple[float, ...]  # CASH prices, one per MES cash minute
    prior_close: float | None  # last trade before 08:30 CT on the front contract
    prev_cash_close: float | None  # the front contract's previous cash-window close


def cache_path(data_dir: Path) -> Path:
    return data_dir / "cross-market" / "minute.parquet"


def _files(raw: Path, market: str, through: date) -> list[Path]:
    found = sorted((raw / "markets-raw" / market).glob(f"{market}.v.0_ohlcv-1m_*.csv"))
    return [p for p in found if date.fromisoformat(p.stem.split("_")[-2]) < through]


def _market(raw: Path, market: str, through: date) -> pd.DataFrame:
    cutoff = pd.Timestamp(through, tz=_CT).tz_convert("UTC")
    frames = []
    for path in _files(raw, market, through):
        bars = pd.read_csv(path, usecols=_COLS)
        ts = pd.to_datetime(bars["ts_event"], utc=True)
        frames.append(bars.assign(ts=ts)[ts < cutoff].drop(columns="ts_event"))
    if not frames:
        return pd.DataFrame()
    bars = pd.concat(frames, ignore_index=True).sort_values("ts")
    ct = bars["ts"].dt.tz_convert(_CT)
    minute = (ct.dt.hour * 60 + ct.dt.minute) - (8 * 60 + 30)
    bars = bars.assign(day=ct.dt.date, minute=minute)
    cash = bars[(bars["minute"] >= 0) & (bars["minute"] < CASH)]
    volume = cash.groupby(["day", "instrument_id"])["volume"].sum().reset_index()
    front = volume.loc[volume.groupby("day")["volume"].idxmax(), ["day", "instrument_id"]]
    last = cash.groupby(["instrument_id", "day"])["close"].last()
    prev = last.groupby(level="instrument_id").shift(1)
    pre = bars[bars["minute"] < 0].groupby(["day", "instrument_id"])["close"].last()
    picked = cash.merge(front, on=["day", "instrument_id"])
    grid = picked.pivot_table(index="day", columns="minute", values="close", aggfunc="last")
    grid = grid.reindex(columns=range(CASH))
    inst = front.set_index("day")["instrument_id"].reindex(grid.index)
    prior = pd.Series([pre.get((d, i)) for d, i in inst.items()], index=grid.index, dtype=float)
    grid[0] = grid[0].fillna(prior)
    grid = grid.ffill(axis=1).astype("float32")
    grid.columns = [f"c{m}" for m in range(CASH)]
    meta = pd.DataFrame({
        "day": grid.index, "market": market, "prior_close": prior.to_numpy(),
        "prev_cash_close": [prev.get((i, d)) for d, i in inst.items()],
    })
    return pd.concat([meta.reset_index(drop=True), grid.reset_index(drop=True)], axis=1)


def build(raw: Path, data_dir: Path, through: date) -> dict[str, int]:
    """Write the cache for every owned market; returns sessions per market."""
    frames = [_market(raw, m, through) for m in MARKETS]
    frame = pd.concat([f for f in frames if not f.empty], ignore_index=True)
    out = cache_path(data_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    frame.to_parquet(tmp, index=False)
    tmp.replace(out)
    return {str(k): int(v) for k, v in frame.groupby("market").size().items()}


def load(data_dir: Path, end: date) -> dict[date, dict[str, MarketPath]]:
    """Paths for sessions before ``end``; empty when no cache was built."""
    path = cache_path(data_dir)
    if not path.exists():
        return {}
    frame = pd.read_parquet(path)
    frame = frame[frame["day"] < end]
    closes = frame[[f"c{i}" for i in range(CASH)]].to_numpy(dtype=float)
    out: dict[date, dict[str, MarketPath]] = {}
    for k, (day, market, prior, prev) in enumerate(
        frame[["day", "market", "prior_close", "prev_cash_close"]].itertuples(index=False)
    ):
        out.setdefault(day, {})[market] = MarketPath(
            tuple(closes[k]), None if pd.isna(prior) else float(prior),
            None if pd.isna(prev) else float(prev))
    return out


def synthetic(day_index: int) -> dict[str, MarketPath]:
    """Invented paths for ``idea-check`` (no licensed data)."""
    rng = np.random.default_rng(day_index)
    out = {}
    for k, market in enumerate(MARKETS):
        start = 100.0 + 10 * k
        steps = rng.normal(0, 0.01 * start / 20, CASH).cumsum()
        out[market] = MarketPath(tuple(start + steps), start, start * 0.999)
    return out
