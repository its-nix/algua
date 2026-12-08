"""Three documented intraday MES ideas on real cash sessions, scored like the H4 recipe.

Each rule sees one complete 08:30-15:00 CT session (390 bars) plus the prior cash close on the
same contract, and returns candidate entries in time order. One position at a time; a candidate
is admitted only after the previous episode is terminal. Entries are limits at the decision close
through the unchanged H3 simulator (fees, stop slippage, timed exit at 14:55 CT).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from statistics import median
from typing import Any

from algua.futures.continuation import SEED, digest
from algua.futures.continuation_real import _peers, _report
from algua.futures.market import MES_TICK_SIZE, MinuteBar
from algua.futures.proposal import Proposal
from algua.futures.simulator import Episode, simulate

Params = dict[str, int]


@dataclass(frozen=True)
class Candidate:
    index: int  # decision bar; entry limit at its close
    side: int  # +1 long, -1 short
    stop: int  # ticks from entry
    target: int  # ticks from entry
    # Optional time exit: the bar index whose open closes the position (or cancels an unfilled
    # entry). It must be at least ``index + 2``; None keeps the fixed bracket to 14:55 CT.
    exit_index: int | None = None
    # Optional managed stop, in ticks: trail the best price since the fill by ``trail``, and move
    # the stop to the entry once the trade is ``breakeven`` ticks in profit. Both are positive.
    trail: int | None = None
    breakeven: int | None = None


def exit_problem(c: Candidate, n_bars: int) -> str | None:
    """Why a candidate's optional exits cannot run, or None. The harness skips such a candidate."""
    if c.exit_index is not None and not c.index + 1 < c.exit_index < n_bars:
        return "exit_index must be index+2..389"
    for name in ("trail", "breakeven"):
        value = getattr(c, name)
        if value is not None and (type(value) is not int or value <= 0):
            return f"{name} must be a positive integer"
    return None


Rule = Callable[[tuple[MinuteBar, ...], int | None, Params], list[Candidate]]


def _t(price: Any) -> int:
    return int(price / MES_TICK_SIZE)


def opening_range_breakout(bars, prior_close, p):
    """First close outside the 08:30-09:00 range, 09:00-13:00, trades the break once."""
    high = max(_t(b.high) for b in bars[:30])
    low = min(_t(b.low) for b in bars[:30])
    for i in range(30, 270):
        close = _t(bars[i].close)
        if close > high:
            return [Candidate(i, 1, p["stop"], p["target"])]
        if close < low:
            return [Candidate(i, -1, p["stop"], p["target"])]
    return []


def gap_fade(bars, prior_close, p):
    """Fade an overnight gap of at least gap_min ticks back toward the prior cash close."""
    if prior_close is None:
        return []
    gap = _t(bars[0].open) - prior_close
    room = abs(_t(bars[0].close) - prior_close)
    if abs(gap) < p["gap_min"] or room < 4 or (_t(bars[0].close) - prior_close) * gap <= 0:
        return []
    return [Candidate(0, -1 if gap > 0 else 1, p["stop"], room)]


def late_momentum(bars, prior_close, p):
    """Prior close -> 09:00 move of at least move_min ticks predicts 14:30 -> close direction."""
    if prior_close is None:
        return []
    move = _t(bars[29].close) - prior_close
    if abs(move) < p["move_min"]:
        return []
    return [Candidate(359, 1 if move > 0 else -1, p["stop"], p["target"])]


IDEAS: dict[str, tuple[Rule, Params, str]] = {
    "opening_range_breakout": (
        opening_range_breakout,
        {"stop": 24, "target": 48},
        "Crabel 1990 / Zarattini-Aziz 2023 opening-range breakout",
    ),
    "gap_fade": (
        gap_fade,
        {"gap_min": 16, "stop": 24},
        "overnight gap partial-fill reversal (index futures folklore; Plastun et al. 2019)",
    ),
    "late_momentum": (
        late_momentum,
        {"move_min": 8, "stop": 16, "target": 40},
        "Gao, Han, Li, Zhou 2018 intraday momentum (first half-hour -> last half-hour)",
    ),
}


def _replay(row: str, bars, c: Candidate) -> Episode:
    bar = bars[c.index]
    entry = _t(bar.close)
    proposal = Proposal(
        f"{row}/{bar.end.isoformat()}",
        bar.contract.symbol,
        "long" if c.side > 0 else "short",
        entry,
        entry - c.side * c.stop,
        entry + c.side * c.target,
    )
    exit_at = None if c.exit_index is None else bars[c.exit_index].start
    return simulate(row, proposal, bar, bars[c.index + 1 :], exit_at, c.trail, c.breakeven)


def _session(row, bars, peer, prior_close, rule, params) -> dict[str, Any]:
    net = control = fills = 0
    available = bars[0].start
    attempts = []
    for c in rule(bars, prior_close, params):
        if bars[c.index].end < available or c.stop <= 0 or c.target <= 0:
            continue
        if exit_problem(c, len(bars)):
            continue
        actual = _replay(row, bars, c)
        base = _replay(row + "/random", peer, c)
        available = actual.terminal_at
        cents, base_cents = int(actual.net_dollars * 100), int(base.net_dollars * 100)
        net, control = net + cents, control + base_cents
        fills += int(actual.entry is not None)
        attempts.append({"outcome": actual.outcome, "net_cents": cents})
    return {"net_cents": net, "control_cents": control, "fills": fills, "attempts": attempts}


def _neighbours(params: Params) -> list[Params]:
    return [{**params, k: v * pct // 100} for k, v in params.items() for pct in (80, 120)]


def evaluate_ideas(sessions: dict[date, tuple[MinuteBar, ...]], split) -> dict[str, Any]:
    days = sorted(sessions)
    prior: dict[date, int | None] = {}
    for before, day in zip([None, *days], days, strict=False):
        same = before is not None and sessions[before][0].contract == sessions[day][0].contract
        prior[day] = _t(sessions[before][-1].close) if same and before else None
    parts = {
        part: [d for d in days if split.partition(d) == part] for part in ("train", "validation")
    }
    peers = {part: _peers(ds) for part, ds in parts.items()}

    def score(name: str, rule: Rule, params: Params) -> dict[str, Any]:
        row = digest(["intraday-ideas-v1", name, params, SEED])
        return {
            part: _report(
                {
                    d: _session(row, sessions[d], sessions[peers[part][d]], prior[d], rule, params)
                    for d in ds
                }
            )
            for part, ds in parts.items()
        }

    out: dict[str, Any] = {}
    trials = 0
    for name, (rule, base, source) in IDEAS.items():
        result = score(name, rule, base)
        others = [score(name, rule, n) for n in _neighbours(base)]
        trials += 1 + len(others)
        for part in parts:
            totals = [other[part]["net_usd"] for other in others]
            report = result[part]
            report["neighbours_net_usd"] = totals
            report["plateau"] = sum(v > 0 for v in totals) >= 0.8 * len(totals) and median(
                totals
            ) >= 0.5 * report["net_usd"]
        out[name] = {"source": source, "params": base, "partitions": result}
    return {"ideas": out, "variants_scored": trials}
