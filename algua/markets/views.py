"""Views of minute bars by local trading day: front contract, prices at a time, daily closes.

Times are minutes after local midnight in the market's quoting zone (Chicago or New York), and
a window ``[lo, hi)`` is half-open. Every view keeps the actual contract, so a return is always
measured within one contract and a roll is visible as a change of ``instrument_id`` (rule 1).
"""

import pandas as pd

from algua.markets.minutes import Minutes


def localize(minutes: Minutes | pd.DataFrame, tz: str) -> pd.DataFrame:
    """The bars with ``day`` (local date) and ``minute`` (minutes after local midnight)."""
    frame = minutes.frame if isinstance(minutes, Minutes) else minutes
    local = frame["ts"].dt.tz_convert(tz)
    return frame.assign(day=local.dt.date, minute=local.dt.hour * 60 + local.dt.minute)


def window(bars: pd.DataFrame, lo: int, hi: int) -> pd.DataFrame:
    return bars[(bars["minute"] >= lo) & (bars["minute"] < hi)]


def front(bars: pd.DataFrame, lo: int, hi: int) -> pd.Series:
    """Per day, the contract with the most volume in ``[lo, hi)`` (ties: lowest id)."""
    volume = window(bars, lo, hi).groupby(["day", "instrument_id"])["volume"].sum()
    return volume.groupby(level="day").idxmax().map(lambda key: key[1]).rename("instrument_id")


def last(bars: pd.DataFrame, lo: int, hi: int, field: str = "close") -> pd.Series:
    """Per (day, contract), the last ``field`` printed in ``[lo, hi)``."""
    return window(bars, lo, hi).groupby(["day", "instrument_id"])[field].last()


def first(bars: pd.DataFrame, lo: int, hi: int, field: str = "open") -> pd.Series:
    return window(bars, lo, hi).groupby(["day", "instrument_id"])[field].first()


def previous(prices: pd.Series) -> pd.Series:
    """Each (day, contract) price's value on that contract's previous day with a price.

    That day may be weeks back for a contract that stopped and restarted trading; callers that
    need yesterday's price must check the date.
    """
    return prices.groupby(level="instrument_id").shift(1)


def daily_close(bars: pd.DataFrame, lo: int, hi: int) -> pd.DataFrame:
    """One row per day: the front contract (most volume in ``[lo, hi)``), its last price in the
    window, and the same contract's last price in the window on its previous day."""
    closes = last(bars, lo, hi)
    prev = previous(closes)
    fronts = front(bars, lo, hi)
    keys = list(fronts.items())
    return pd.DataFrame({
        "instrument_id": fronts.to_numpy(),
        "close": [closes[k] for k in keys],
        "prev_close": [prev[k] for k in keys],
    }, index=pd.Index(fronts.index, name="day"))
