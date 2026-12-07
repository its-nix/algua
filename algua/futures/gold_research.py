"""Preregistered gold test: the European-morning move continues into the US session (MGC).

Rules, costs, checks and pass criteria are fixed by
docs/research/2026-12-06-mgc-europe-to-us-preregistration.md. Prices come from full-size gold
by volume rank (Databento ``GC.v.0``, actual contracts), P&L is booked at MGC size ($1 per $0.10
tick). "The 02:00 bar" and "the 07:00 bar" are the minute bars that close at 02:00 and 07:00 CT.
Fills mirror H3: a limit fills only when price trades through it, stops and the timed exit slip
1 tick, a bar that opens beyond the target exits at the target, and stop beats target in one bar.
A minute with no trades simply has no bar. The sealed window is never read: only raw files that
start before it are opened, and rows at or after its start are dropped on read.
"""

from collections import Counter
from datetime import UTC, date, datetime, time
from pathlib import Path
from statistics import mean, median, pstdev
from typing import Any

import pandas as pd

from algua.futures.continuation import CT, SEED, digest
from algua.futures.continuation_real import _peers, _report
from algua.futures.price_partitions import PartitionDates

SPLIT = PartitionDates(date(2010, 6, 7), date(2023, 11, 26), date(2024, 11, 26), date(2026, 11, 26))
# Amendment 1 (2026-12-06): $100 research-only risk band, 1:3 kept. See the preregistration.
BASE = {"lookback": 20, "k_pct": 100, "stop": 100, "target": 300}
FEE_CENTS = 100  # per side, MGC all-in rounded up
TICK_CENTS = 100  # MGC: $1 per $0.10 tick
STRESS_TICKS = 1  # extra slippage on every fill
_SIGNAL, _DECISION = 119, 419  # bar-start minutes of the bars closing at 02:00 and 07:00 CT
_US_START, _EXPIRY, _TIMED, _END = 420, 885, 895, 900  # 07:00, 14:45, 14:55, 15:00
_MIN_US_MINUTES = 450

Bar = tuple[int, int, int, int, int]  # (minute of day CT, open, high, low, close) in ticks
Day = tuple[int, int, tuple[Bar, ...]]  # (E ticks 02:00->07:00, 07:00 close, US bars)


def _ticks(series: pd.Series) -> pd.Series:
    return (series * 10).round().astype("int64")


def load(raw_dir: Path, split: PartitionDates = SPLIT) -> tuple[dict[date, Day], Counter]:
    cutoff = pd.Timestamp(datetime.combine(split.sealed_start, time(0), CT).astimezone(UTC))
    frames = []
    for path in sorted(raw_dir.glob("GC.v.0_ohlcv-1m_*.csv")):
        if date.fromisoformat(path.stem.split("_")[2]) >= split.sealed_start:
            continue  # sealed: never opened
        cols = ["ts_event", "instrument_id", "open", "high", "low", "close"]
        frame = pd.read_csv(path, usecols=cols, parse_dates=["ts_event"])
        frames.append(frame[frame["ts_event"] < cutoff])
    data = pd.concat(frames, ignore_index=True)
    ct = data["ts_event"].dt.tz_convert(CT)
    data["day"] = ct.dt.date
    data["minute"] = ct.dt.hour * 60 + ct.dt.minute
    data = data[(data["minute"] >= _SIGNAL) & (data["minute"] < _END)]
    for col in ("open", "high", "low", "close"):
        data[col] = _ticks(data[col])
    days: dict[date, Day] = {}
    skipped: Counter[str] = Counter()
    for day, rows in data.groupby("day"):
        if not split.train_start <= day < split.sealed_start:
            continue
        rows = rows.sort_values("minute")
        by_minute = rows.set_index("minute")
        us = rows[rows["minute"] >= _US_START]
        if _SIGNAL not in by_minute.index or _DECISION not in by_minute.index:
            skipped["missing_signal_bar"] += 1
        elif len(us) < _MIN_US_MINUTES:
            skipped["short_us_session"] += 1
        elif rows["instrument_id"].nunique() != 1:
            skipped["contract_change"] += 1
        else:
            entry = int(by_minute.at[_DECISION, "close"])
            signal = entry - int(by_minute.at[_SIGNAL, "close"])
            bars = tuple(
                (int(m), int(o), int(h), int(lo), int(c))
                for m, o, h, lo, c in us[["minute", "open", "high", "low", "close"]].itertuples(
                    index=False
                )
            )
            days[day] = (signal, entry, bars)
    return days, skipped


def simulate(bars: tuple[Bar, ...], side: int, limit: int, stop: int, target: int):
    """(outcome, gross ticks or None if never filled) for one bracket held to 14:55 CT."""
    stop_px, target_px = limit - side * stop, limit + side * target
    filled = False
    close = limit
    for minute, opening, high, low, close in bars:
        timed = minute >= _TIMED
        if not filled and minute >= _EXPIRY:
            return "expired", None
        held_at_open = filled
        if held_at_open and not timed and (opening - target_px) * side > 0:
            return "target", target
        if not filled:
            if not ((low < limit) if side > 0 else (high > limit)):
                continue
            filled = True
            held_at_open = (opening - limit) * side < 0
        adverse = opening if timed else (low if side > 0 else high)
        if (adverse - stop_px) * side <= 0:
            worst = min(opening * side, stop_px * side) * side
            return "stop", (worst - limit) * side - 1
        if timed:
            return "force_flat", (opening - limit) * side - 1
        favorable = (high if side > 0 else low) if held_at_open else close
        if (favorable - target_px) * side > 0:
            return "target", target
    if not filled:
        return "expired", None
    return "late_flat", (close - limit) * side - 1


def _net(gross: int | None, stressed: bool) -> int:
    if gross is None:
        return 0
    return gross * TICK_CENTS - 2 * FEE_CENTS - (2 * STRESS_TICKS * TICK_CENTS if stressed else 0)


def _scale(days: dict[date, Day], lookback: int) -> dict[date, float]:
    ordered = sorted(days)
    moves = [abs(days[d][0]) for d in ordered]
    return {d: mean(moves[i - lookback : i]) for i, d in enumerate(ordered) if i >= lookback}


def _t(values: list[int]) -> float | None:
    spread = pstdev(values) if len(values) > 1 else 0
    return round(mean(values) / (spread / len(values) ** 0.5), 2) if spread else None


def score(days: dict[date, Day], params: dict[str, int], split: PartitionDates = SPLIT):
    scale = _scale(days, params["lookback"])
    out: dict[str, Any] = {}
    for part in ("train", "validation"):
        used = [d for d in scale if split.partition(d) == part]
        peers = _peers(used) if used else {}
        results: dict[date, dict[str, Any]] = {}
        base_total = 0
        for d in used:
            signal, entry, bars = days[d]
            empty = {"net_cents": 0, "control_cents": 0, "fills": 0, "attempts": []}
            if abs(signal) * 100 < params["k_pct"] * scale[d] or signal == 0:
                results[d] = empty
                continue
            side = 1 if signal > 0 else -1
            outcome, gross = simulate(bars, side, entry, params["stop"], params["target"])
            _, peer_entry, peer_bars = days[peers[d]]
            _, peer_gross = simulate(peer_bars, side, peer_entry, params["stop"], params["target"])
            net = _net(gross, stressed=True)
            base_total += _net(gross, stressed=False)
            results[d] = {
                "net_cents": net,
                "control_cents": _net(peer_gross, stressed=True),
                "fills": int(gross is not None),
                "attempts": [{"outcome": outcome, "net_cents": net}],
            }
        report = _report(results)
        report["base_cost_net_usd"] = base_total / 100
        report["session_t"] = _t([r["net_cents"] for r in results.values()])
        out[part] = report
    return out


def checks(raw_dir: Path, days: dict[date, Day], split: PartitionDates = SPLIT):
    ranges = [
        max(b[2] for b in bars if b[0] < _TIMED) - min(b[3] for b in bars if b[0] < _TIMED)
        for d, (_, _, bars) in days.items()
        if split.partition(d) == "validation"
    ]
    range_median = median(ranges) if ranges else None
    bbo = pd.concat(
        pd.read_csv(p, usecols=["ts_recv", "bid_px_00", "ask_px_00"], parse_dates=["ts_recv"])
        for p in sorted(raw_dir.glob("MGC.v.0_bbo-1m_*.csv"))
    )
    ct = bbo["ts_recv"].dt.tz_convert(CT)
    minute = ct.dt.hour * 60 + ct.dt.minute
    window = bbo[(minute >= _US_START) & (minute < _TIMED) & ct.dt.weekday.lt(5)]
    gaps = ((window["ask_px_00"] - window["bid_px_00"]) * 10).round()
    spread = median(gaps) if len(window) else None
    return {
        "risk_band": {
            "validation_median_us_range_ticks": range_median,
            "stop_ticks": BASE["stop"],
            "pass": range_median is not None and BASE["stop"] * 4 >= range_median,
        },
        "spread": {
            "mgc_median_spread_ticks": spread,
            "pass": spread is not None and spread <= 2,
        },
    }


def run(raw_dir: Path) -> dict[str, Any]:
    days, skipped = load(raw_dir)
    meta = {
        "preregistration": "docs/research/2026-12-06-mgc-europe-to-us-preregistration.md",
        "evidence": "research_backtest",
        "partitions": {"train": [str(SPLIT.train_start), str(SPLIT.validation_start)],
                       "validation": [str(SPLIT.validation_start), str(SPLIT.sealed_start)],
                       "sealed": "not read"},
        "days_loaded": len(days),
        "days_skipped": dict(skipped),
    }
    gate = checks(raw_dir, days)
    if not all(c["pass"] for c in gate.values()):
        return {**meta, "checks": gate, "scored": False, "verdict": "does_not_fit"}
    base = score(days, BASE)
    neighbours = [{**BASE, k: v * pct // 100} for k, v in BASE.items() for pct in (80, 120)]
    others = [score(days, n)["train"]["net_usd"] for n in neighbours]
    train, validation = base["train"], base["validation"]
    criteria = {
        "train_net_positive_t2": train["net_usd"] > 0 and (train["session_t"] or 0) >= 2,
        "beats_random_control": train["excess_over_control_usd"] > 0,
        "plateau": sum(v > 0 for v in others) >= 0.8 * len(others)
        and median(others) >= 0.5 * train["net_usd"],
        "deletion_robust": train["robustness"] == "pass",
        "validation_non_negative": validation["net_usd"] >= 0,
    }
    return {
        **meta,
        "checks": gate,
        "scored": True,
        "row": digest(["gold-europe-us-v1", BASE, SEED]),
        "params": BASE,
        "partitions": base,
        "neighbours_train_net_usd": others,
        "criteria": criteria,
        "verdict": "holdout_candidate" if all(criteria.values()) else "rejected",
    }
