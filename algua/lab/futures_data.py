"""Daily ``futures_1d`` panel for the lab, built from the owned Databento minute files.

Eight markets: S&P (ES ``v.0`` until MES lists on 2019-05-06, then the MES contract files), gold,
crude, natural gas, euro, yen, 10-year Treasury and copper (``<root>.v.0``, actual contracts by
volume rank). A session runs 17:00 -> 16:00 Chicago time and is labelled by its end date. The
daily close is the session's last bar.

Returns stay inside one contract: the front contract's close over its own previous close. When
the front contract changes and the new one has no previous close in the files (``v.0`` shows one
contract a day), that day's return is the new contract's open-to-close move, so the overnight gap
on roll days is lost. The roll day is flagged in ``extra["roll"]``. The evaluator charges a round
trip on the position held through it. Prices are rebuilt as a ratio-adjusted index from those
returns. A market holiday carries the last close forward, for at most 5 sessions.

The futures sealed window starts on 2024-11-26 (PRD §9.2). Raw files starting at or after it are
never opened; later rows, and the session that ends on the sealed date, are dropped on read.
Only the research store is written.
"""

from pathlib import Path

import pandas as pd

FUTURES_SEALED = pd.Timestamp("2024-11-26")
MES_START = pd.Timestamp("2019-05-06")
MARKETS = {  # column -> (folder under the raw root, file prefix)
    "ES": ("markets-raw/ES", "ES.v.0"), "GC": ("gold-raw", "GC.v.0"),
    "CL": ("markets-raw/CL", "CL.v.0"), "NG": ("markets-raw/NG", "NG.v.0"),
    "6E": ("markets-raw/6E", "6E.v.0"), "6J": ("markets-raw/6J", "6J.v.0"),
    "ZN": ("markets-raw/ZN", "ZN.v.0"), "HG": ("markets-raw/HG", "HG.v.0"),
}
_COLS = ["ts_event", "instrument_id", "open", "high", "low", "close", "volume"]


def _file_start(path: Path) -> pd.Timestamp:
    return pd.Timestamp(path.stem.split("_")[-2])  # <prefix>_<schema>_<start>_<end>.csv


def _sessions(path: Path) -> pd.DataFrame:
    """One row per (session, instrument): first open, high, low, last close, volume."""
    bars = pd.read_csv(path, usecols=_COLS)
    ts = pd.to_datetime(bars["ts_event"], utc=True)
    bars = bars[ts < FUTURES_SEALED.tz_localize("UTC")]
    ct = ts[bars.index].dt.tz_convert("America/Chicago")
    bars = bars.assign(session=(ct + pd.Timedelta(hours=7)).dt.tz_localize(None).dt.normalize(),
                       ts=ts[bars.index]).sort_values("ts")
    bars = bars[bars["session"] < FUTURES_SEALED]  # a session ending in the sealed window
    return bars.groupby(["session", "instrument_id"], as_index=False).agg(
        open=("open", "first"), high=("high", "max"), low=("low", "min"),
        close=("close", "last"), volume=("volume", "sum"))


def _files(raw_root: Path, folder: str, prefix: str) -> list[Path]:
    found = sorted((raw_root / folder).glob(f"{prefix}_*.csv"))
    return [p for p in found if _file_start(p) < FUTURES_SEALED]


def market_daily(raw_root: Path, market: str) -> pd.DataFrame:
    """Front-contract daily rows for one market: open/high/low/close/volume/ret/roll."""
    folder, prefix = MARKETS[market]
    parts = [_sessions(p) for p in _files(raw_root, folder, prefix)]
    rows = pd.concat(parts, ignore_index=True)
    if market == "ES":
        rows = rows[rows["session"] < MES_START]
        mes = [_sessions(p) for p in sorted((raw_root / "mes-raw").glob("MES*.csv"))
               if _file_start(p) < FUTURES_SEALED]
        mes_rows = pd.concat(mes, ignore_index=True)
        rows = pd.concat([rows, mes_rows[mes_rows["session"] >= MES_START]], ignore_index=True)
    rows = rows.groupby(["session", "instrument_id"], as_index=False).agg(
        open=("open", "first"), high=("high", "max"), low=("low", "min"),
        close=("close", "last"), volume=("volume", "sum"))
    front = rows.loc[rows.groupby("session")["volume"].idxmax()].set_index("session").sort_index()
    by_key = rows.set_index(["session", "instrument_id"])["close"]
    prev_session = pd.Series(front.index, index=front.index).shift(1)
    prev_close = [by_key.get((p, i)) if pd.notna(p) else None
                  for p, i in zip(prev_session, front["instrument_id"], strict=True)]
    prev = pd.Series(prev_close, index=front.index, dtype=float)
    ret = (front["close"] / prev - 1).where(prev.notna(), front["close"] / front["open"] - 1)
    ret.iloc[0] = 0.0
    roll = front["instrument_id"].ne(front["instrument_id"].shift(1))
    roll.iloc[0] = False
    level = (1 + ret).cumprod() * front["close"].iloc[0]
    scale = level / front["close"]
    return pd.DataFrame({
        "open": front["open"] * scale, "high": front["high"] * scale,
        "low": front["low"] * scale, "close": level, "volume": front["volume"],
        "ret": ret, "roll": roll,
    })


def build(raw_root: Path) -> dict[str, pd.DataFrame]:
    """Wide frames indexed by session (UTC midnight labels), one column per market."""
    daily = {m: market_daily(raw_root, m) for m in MARKETS}
    index = pd.DatetimeIndex(sorted(set().union(*(d.index for d in daily.values()))))
    out: dict[str, pd.DataFrame] = {}
    for field in ("open", "high", "low", "close", "volume", "roll"):
        out[field] = pd.DataFrame({m: d[field].reindex(index) for m, d in daily.items()})
    first = {m: d.index[0] for m, d in daily.items()}
    close = out["close"].ffill(limit=5)
    for m, start in first.items():
        close.loc[close.index < start, m] = float("nan")
    for field in ("open", "high", "low"):
        out[field] = out[field].fillna(close)
    out["close"] = close
    out["volume"] = out["volume"].fillna(0.0)
    out["roll"] = out["roll"].astype("boolean").fillna(False).astype(bool)
    for name, frame in out.items():
        frame.index = frame.index.tz_localize("UTC")
        frame.index.name = "ts"
        out[name] = frame
    return out
