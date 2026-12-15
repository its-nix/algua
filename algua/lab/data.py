"""Free research data lake for the lab: cross-asset ETFs, crypto perpetuals, FRED macro.

``refresh_*`` download (network); ``load`` reads local parquet only. Research loads stop before
``SEALED_START``; only the sealed judge passes ``sealed=True``. Everything lives under
``ALGUA_LAB_DIR`` (default ``~/algua-data/lab``), outside the repository.
"""

import io
import os
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import date
from functools import lru_cache
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

import pandas as pd

from algua.markets import daily

TRAIN_END = pd.Timestamp("2022-12-01", tz="UTC")
SEALED_START = pd.Timestamp("2024-12-01", tz="UTC")

ETF_UNIVERSE = (
    "SPY QQQ IWM DIA MDY XLB XLE XLF XLI XLK XLP XLU XLV XLY XLRE XLC IWD IWF IWN IWO "
    "EFA EEM EWJ EWG EWU EWC EWA EWZ EWH EWT EWY FXI EWW EWS EWP EWI EWQ EWL EWN EWD INDA "
    "SHY IEI IEF TLT TIP LQD HYG EMB AGG MUB BIL GLD SLV USO UNG DBA DBC DBB GDX "
    "UUP FXE FXY FXB FXA FXC FXF VNQ IYR"
).split()
INDEXES = ("^VIX", "^VIX3M", "^VIX9D", "^VVIX", "^SKEW")
# 2020-era large caps, including later-delisted ones, to limit survivorship bias.
CRYPTO_UNIVERSE = (
    "BTC ETH BNB XRP ADA DOGE LTC BCH LINK DOT XLM EOS TRX ETC ATOM VET THETA FIL UNI AAVE "
    "SOL AVAX SUSHI MATIC LUNA XTZ ALGO NEO"
).split()
FUTURES = ("ES", "GC", "CL", "NG", "6E", "6J", "ZN", "HG")  # ES is the stitched S&P
# FRED series -> publication lag in calendar days before a value may be used.
FRED_SERIES = {
    "VIXCLS": 1, "DGS3MO": 1, "DGS2": 1, "DGS10": 1, "DGS30": 1, "T10Y2Y": 1, "T10Y3M": 1,
    "BAMLH0A0HYM2": 1, "BAMLC0A0CM": 1, "DTWEXBGS": 1, "DFII10": 1, "T5YIE": 1,
    "DCOILWTICO": 1, "ICSA": 7, "NFCI": 7, "UMCSENT": 35, "CPIAUCSL": 45, "UNRATE": 35,
}
# per side, per unit turnover; futures also pay a round trip on each roll (``extra["roll"]``)
COST_BPS = {"etf_1d": 3.0, "crypto_1d": 6.0, "crypto_1h": 6.0, "futures_1d": 3.0}
PERIODS = {"etf_1d": 252, "crypto_1d": 365, "crypto_1h": 8760, "futures_1d": 252}
BENCHMARK = {"etf_1d": "SPY", "crypto_1d": "BTCUSDT", "crypto_1h": "BTCUSDT", "futures_1d": "ES"}
DATASETS = tuple(COST_BPS)


def lab_dir() -> Path:
    return Path(os.environ.get("ALGUA_LAB_DIR", Path.home() / "algua-data" / "lab"))


def _store(sealed: bool) -> Path:
    """``raw/full`` holds everything; ``raw/research`` holds only rows before SEALED_START."""
    return lab_dir() / "raw" / ("full" if sealed else "research")


def _publish(frame: pd.DataFrame, name: str, ts: str | None = None) -> None:
    """Write the full file and a research copy that physically excludes sealed rows."""
    for sealed in (True, False):
        _store(sealed).mkdir(parents=True, exist_ok=True)
    frame.to_parquet(_store(True) / name)
    when = frame[ts] if ts else frame.index.to_series()
    stamps = pd.DatetimeIndex(when)
    cut = SEALED_START if stamps.tz is not None else SEALED_START.tz_localize(None)
    frame[(stamps < cut)].to_parquet(_store(False) / name)


def migrate_legacy() -> None:
    """Move files written by the first refresh (flat ``raw/``) into the split layout."""
    raw = lab_dir() / "raw"
    for path in raw.glob("*.parquet"):
        try:
            frame = pd.read_parquet(path)
            ts = "ts" if "ts" in frame else "date" if "date" in frame else None
            _publish(frame, path.name, ts)
            path.unlink()
        except FileNotFoundError:  # another process migrated it first
            continue


@dataclass(frozen=True)
class Panel:
    """Wide frames (index: bar label, UTC; columns: symbols) plus aligned extra frames."""

    name: str
    open: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame
    extra: dict[str, pd.DataFrame] = field(default_factory=dict)

    @property
    def cost_bps(self) -> float:
        return COST_BPS[self.name]

    @property
    def periods_per_year(self) -> int:
        return PERIODS[self.name]

    @property
    def benchmark(self) -> str:
        return BENCHMARK[self.name]

    def until(self, end: pd.Timestamp) -> "Panel":
        cut = {k: v[v.index < end] for k, v in self.extra.items()}
        frames = {k: getattr(self, k)[self.close.index < end] for k in _OHLCV}
        return replace(self, extra=cut, **frames)


_OHLCV = ("open", "high", "low", "close", "volume")


# ---------------------------------------------------------------- refresh (network)


def refresh_etf() -> dict:
    import yfinance as yf

    raw = yf.download(list(ETF_UNIVERSE), start="1995-01-01", auto_adjust=True,
                      progress=False, threads=True)
    long = raw.stack(level=1, future_stack=True).reset_index()
    long.columns = [str(c).lower() for c in long.columns]
    long = long.rename(columns={"ticker": "symbol"}).dropna(subset=["close"])
    _publish(long.reset_index(drop=True), "etf_1d.parquet", "date")
    idx = yf.download(list(INDEXES), start="1990-01-01", auto_adjust=False, progress=False)
    _publish(idx["Close"], "indexes.parquet")
    return {"etf_rows": len(long), "symbols": int(long["symbol"].nunique())}


def refresh_fred() -> dict:
    series = {}
    for sid in FRED_SERIES:
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
        with urlopen(url, timeout=60) as resp:
            frame = pd.read_csv(io.BytesIO(resp.read()), na_values=".")
        frame.columns = ["date", sid]
        series[sid] = frame.set_index(pd.to_datetime(frame["date"]))[sid].astype(float)
    _publish(pd.DataFrame(series), "fred.parquet")
    return {"fred_series": len(series)}


def _months(start: date, end: date) -> list[str]:
    return [p.strftime("%Y-%m") for p in pd.period_range(start, end, freq="M")]


def _zip_csv(url: str) -> pd.DataFrame | None:
    try:
        with urlopen(url, timeout=120) as resp:
            blob = resp.read()
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        return pd.read_csv(zf.open(zf.namelist()[0]), header=None, dtype=str)


def _crypto_symbol(base: str) -> tuple[list[pd.DataFrame], list[pd.DataFrame]]:
    sym = f"{base}USDT"
    root = "https://data.binance.vision/data/futures/um/monthly"
    bars, funding = [], []
    for month in _months(date(2019, 9, 1), date.today()):
        k = _zip_csv(f"{root}/klines/{sym}/1h/{sym}-1h-{month}.zip")
        if k is not None:
            k = k[pd.to_numeric(k[0], errors="coerce").notna()].iloc[:, [0, 1, 2, 3, 4, 7, 10]]
            k.columns = ["ts", "open", "high", "low", "close", "quote_volume", "taker_buy_quote"]
            bars.append(k.assign(symbol=sym))
        f = _zip_csv(f"{root}/fundingRate/{sym}/{sym}-fundingRate-{month}.zip")
        if f is not None:
            f = f[pd.to_numeric(f[0], errors="coerce").notna()].iloc[:, [0, 2]]
            f.columns = ["ts", "rate"]
            funding.append(f.assign(symbol=sym))
    return bars, funding


def _ms(series: pd.Series) -> pd.Series:
    values = pd.to_numeric(series)
    values = values.where(values < 1e14, values // 1000)  # microsecond files
    return pd.to_datetime(values, unit="ms", utc=True)


def refresh_crypto() -> dict:
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(_crypto_symbol, CRYPTO_UNIVERSE))
    bars = pd.concat([b for r in results for b in r[0]], ignore_index=True)
    bars["ts"] = _ms(bars["ts"])
    for col in ("open", "high", "low", "close", "quote_volume", "taker_buy_quote"):
        bars[col] = pd.to_numeric(bars[col])
    bars = bars.drop_duplicates(["symbol", "ts"]).reset_index(drop=True)
    _publish(bars, "crypto_1h.parquet", "ts")
    funding = pd.concat([f for r in results for f in r[1]], ignore_index=True)
    funding["ts"] = _ms(funding["ts"])
    funding["rate"] = pd.to_numeric(funding["rate"])
    _publish(funding.drop_duplicates(["symbol", "ts"]).reset_index(drop=True), "funding.parquet",
             "ts")
    return {"crypto_rows": len(bars), "symbols": int(bars["symbol"].nunique()),
            "funding_rows": len(funding)}


def refresh_futures() -> dict:
    """Build ``futures_1d`` from owned Databento minute files (no network; research rows only)."""
    root = Path(os.environ.get("ALGUA_FUTURES_RAW_DIR", Path.home() / "algua-data"))
    panel, prints = daily.panel(root, FUTURES)
    frames = {f: panel[f] for f in (*_OHLCV, "roll")}
    _store(False).mkdir(parents=True, exist_ok=True)
    wide = pd.concat({k: v.astype(float) for k, v in frames.items()}, axis=1)
    wide.columns = [f"{field}|{market}" for field, market in wide.columns]
    wide.to_parquet(_store(False) / "futures_1d.parquet")
    close = frames["close"]
    return {"futures_sessions": len(close), "markets": list(close.columns),
            "first": str(close.index[0].date()), "last": str(close.index[-1].date()),
            "data": prints}


# ---------------------------------------------------------------- load (local only)


def _wide(long: pd.DataFrame, value: str) -> pd.DataFrame:
    return long.pivot(index="ts", columns="symbol", values=value).sort_index()


def _fred_on(index: pd.DatetimeIndex, sealed: bool) -> pd.DataFrame:
    path = _store(sealed) / "fred.parquet"
    if not path.exists():
        return pd.DataFrame(index=index)
    fred = pd.read_parquet(path)
    cols = {}
    for sid, lag in FRED_SERIES.items():
        if sid in fred:
            s = fred[sid].dropna()
            s.index = pd.DatetimeIndex(s.index).tz_localize("UTC") + pd.Timedelta(days=lag)
            cols[sid] = s.reindex(s.index.union(index)).ffill().reindex(index)
    return pd.DataFrame(cols, index=index)


@lru_cache(maxsize=8)
def _load_full(name: str, sealed: bool = False) -> Panel:
    migrate_legacy()
    raw = _store(sealed)
    if name == "futures_1d":
        if sealed:
            raise ValueError("futures_1d has no sealed store; its sealed screen is not built")
        wide = pd.read_parquet(raw / "futures_1d.parquet")
        part = {f: wide.filter(like=f"{f}|").rename(columns=lambda c: c.split("|", 1)[1])
                for f in (*_OHLCV, "roll")}
        roll = part.pop("roll").astype(bool)
        return Panel(name, extra={"roll": roll}, **part)
    if name == "etf_1d":
        long = pd.read_parquet(raw / "etf_1d.parquet")
        long["ts"] = pd.to_datetime(long["date"]).dt.tz_localize("UTC")
        frames = {k: _wide(long, k) for k in _OHLCV}
        idx = pd.read_parquet(raw / "indexes.parquet")
        idx.index = pd.DatetimeIndex(idx.index).tz_localize("UTC")
        index = frames["close"].index
        # CBOE indexes close at 16:15 ET, after the 16:00 ETF close: lag one bar.
        extra = {"index": idx.reindex(index).ffill().shift(1), "fred": _fred_on(index, sealed)}
        return Panel(name, extra=extra, **frames)
    long = pd.read_parquet(raw / "crypto_1h.parquet")
    long["volume"] = long["quote_volume"]
    funding = pd.read_parquet(raw / "funding.parquet")
    step = pd.Timedelta(hours=1) if name == "crypto_1h" else pd.Timedelta(days=1)
    if name == "crypto_1d":  # sort by the hourly stamp FIRST, then group by UTC day
        long = long.sort_values(["symbol", "ts"]).assign(day=long["ts"].dt.floor("D"))
        long = long.groupby(["symbol", "day"], as_index=False, sort=True).agg(
            open=("open", "first"), high=("high", "max"), low=("low", "min"),
            close=("close", "last"), volume=("volume", "sum"),
            taker_buy_quote=("taker_buy_quote", "sum")).rename(columns={"day": "ts"})
    frames = {k: _wide(long, k) for k in _OHLCV}
    index = frames["close"].index
    # A funding event at time t is paid by the position decided at the close of the bar before
    # the bar that contains t: label = floor(t - 1ms) - one bar.
    # Settlement stamps jitter by milliseconds; snap to the minute first so 08:00:00.005 is the
    # 08:00 settlement, paid by the position held through 08:00.
    stamp = funding["ts"].dt.round("min")
    funding["ts"] = (stamp - pd.Timedelta(milliseconds=1)).dt.floor(step) - step
    paid = funding.groupby(["ts", "symbol"])["rate"].sum().unstack().reindex(index).fillna(0.0)
    extra = {"funding": paid, "taker_buy_quote": _wide(long, "taker_buy_quote"),
             "fred": _fred_on(index, sealed)}
    return Panel(name, extra=extra, **frames)


def load(name: str, *, sealed: bool = False) -> Panel:
    if name not in DATASETS:
        raise ValueError(f"unknown dataset {name!r}; choose from {DATASETS}")
    if sealed:
        return _load_full(name, True)
    return _load_full(name, False).until(SEALED_START)  # research store is already cut
