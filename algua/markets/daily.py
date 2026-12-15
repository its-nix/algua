"""Daily front-contract sessions and the multi-market daily panel, from the shared reader.

A session runs 17:00 -> 16:00 Chicago time and is labelled by its end date (a bar between 16:00
and 17:00, such as a late print, belongs to the session that just ended). Its bar is the first
open, high, low, last close and total volume of each contract. The front contract is the one with
the most session volume. Returns stay inside one contract: the front's close over its own close on
the previous front session. When the front changed and the new contract has no close on that
session (``v.0`` shows one contract a day), the day's return is its open-to-close move, so the gap
on roll days is lost. ``roll`` marks a change of contract and ``roll_gap`` marks such an
open-to-close day: its return was not tradable from the prior close, so a new study must not treat
it as one. Prices form a ratio-adjusted index from those returns.

``panel`` joins markets on the union of sessions; a holiday carries the last close forward for at
most ``FILL_LIMIT`` sessions. The S&P column is ES before 2019-05-06, then MES. Reads stop at the
sealed start, and the session ending on the sealed date is dropped.
"""

from datetime import date
from pathlib import Path

import pandas as pd

from algua.markets.minutes import Minutes, read
from algua.markets.specs import CT, MES_START, SEALED

FILL_LIMIT = 5
FIELDS = ("open", "high", "low", "close", "volume", "roll", "roll_gap")


def contract_sessions(minutes: Minutes) -> pd.DataFrame:
    """One row per (session, instrument): first open, high, low, last close, volume."""
    bars = minutes.frame
    ct = bars["ts"].dt.tz_convert(CT)
    session = (ct + pd.Timedelta(hours=7)).dt.tz_localize(None).dt.normalize()
    bars = bars.assign(session=session)
    bars = bars[bars["session"] < pd.Timestamp(minutes.through)]
    return bars.groupby(["session", "instrument_id"], as_index=False).agg(
        open=("open", "first"), high=("high", "max"), low=("low", "min"),
        close=("close", "last"), volume=("volume", "sum"))


def front_sessions(rows: pd.DataFrame) -> pd.DataFrame:
    """Front-contract daily rows: open/high/low/close (ratio-adjusted), volume, ret, roll."""
    if rows.empty:
        raise ValueError("no sessions to build front-contract rows from")
    rows = rows.groupby(["session", "instrument_id"], as_index=False).agg(
        open=("open", "first"), high=("high", "max"), low=("low", "min"),
        close=("close", "last"), volume=("volume", "sum"))
    front = rows.loc[rows.groupby("session")["volume"].idxmax()].set_index("session").sort_index()
    by_key = rows.set_index(["session", "instrument_id"])["close"]
    prev_session = pd.Series(front.index, index=front.index).shift(1)
    prev = pd.Series([by_key.get((p, i)) if pd.notna(p) else None
                      for p, i in zip(prev_session, front["instrument_id"], strict=True)],
                     index=front.index, dtype=float)
    ret = (front["close"] / prev - 1).where(prev.notna(), front["close"] / front["open"] - 1)
    ret.iloc[0] = 0.0
    gap = prev.isna()
    gap.iloc[0] = False
    roll = front["instrument_id"].ne(front["instrument_id"].shift(1))
    roll.iloc[0] = False
    level = (1 + ret).cumprod() * front["close"].iloc[0]
    scale = level / front["close"]
    return pd.DataFrame({
        "open": front["open"] * scale, "high": front["high"] * scale,
        "low": front["low"] * scale, "close": level, "volume": front["volume"],
        "ret": ret, "roll": roll, "roll_gap": gap,
    })


def market(raw: Path, root: str, through: date = SEALED, cache: Path | None = None
           ) -> tuple[pd.DataFrame, dict[str, str]]:
    """``front_sessions`` of one market (``ES`` is the stitched S&P) and the data fingerprints."""
    if root != "ES":
        minutes = read(raw, root, through, cache)
        return front_sessions(contract_sessions(minutes)), {root: minutes.fingerprint}
    es = read(raw, "ES", through, cache)
    if through <= MES_START:  # no MES session exists yet
        return front_sessions(contract_sessions(es)), {"ES": es.fingerprint}
    mes = read(raw, "MES", through, cache)
    start = pd.Timestamp(MES_START)
    a, b = contract_sessions(es), contract_sessions(mes)
    a, b = a[a["session"] < start], b[b["session"] >= start]
    if set(a["instrument_id"]) & set(b["instrument_id"]):
        raise ValueError("ES and MES share an instrument id; the roll at the switch would be lost")
    rows = pd.concat([a, b], ignore_index=True)
    return front_sessions(rows), {"ES": es.fingerprint, "MES": mes.fingerprint}


def panel(raw: Path, roots: tuple[str, ...], through: date = SEALED, cache: Path | None = None
          ) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """Wide frames (one column per market) on the union of sessions, indexed at UTC midnight."""
    if not roots:
        raise ValueError("name at least one market")
    daily, prints = {}, {}
    for root in roots:
        daily[root], p = market(raw, root, through, cache)
        prints.update(p)
    index = pd.DatetimeIndex(sorted(set().union(*(d.index for d in daily.values()))))
    out = {f: pd.DataFrame({m: d[f].reindex(index) for m, d in daily.items()}) for f in FIELDS}
    close = out["close"].ffill(limit=FILL_LIMIT)
    for m, d in daily.items():
        close.loc[close.index < d.index[0], m] = float("nan")
    for f in ("open", "high", "low"):
        out[f] = out[f].fillna(close)
    out["close"] = close
    out["volume"] = out["volume"].fillna(0.0)
    for flag in ("roll", "roll_gap"):
        out[flag] = out[flag].astype("boolean").fillna(False).astype(bool)
    for frame in out.values():
        frame.index = frame.index.tz_localize("UTC")
        frame.index.name = "ts"
    return out, prints
