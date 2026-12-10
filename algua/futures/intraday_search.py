"""Second intraday MES search round: three PREREGISTERED ideas, scored once on real history.

Preregistered 2026-12-06, before any of these rules was run on real data. Desk rules are fixed:
one contract, limit entry at the decision-minute close, a fixed bracket, timed exit at 14:55 CT
and flat by 15:00 CT through the unchanged H3 simulator ($0.60/side, 1-tick stop and timed-exit
slippage, limits fill only when price trades through). Judged on train; validation only confirms.
Each idea is scored at its base parameters and at the 80%/120% neighbour of every numeric
parameter, with no other tuning: 9 + 7 + 9 = 25 variants this round (about 31 before it).
"Range" is a cash session's high minus low in ticks; history is the prior loaded sessions (a
skipped incomplete day is simply absent). Every rule takes at most one decision per checkpoint
and the harness admits a candidate only after the previous episode is terminal.

1. ``vwap_reversion`` -- dealer-gamma mean reversion. When options dealers are net long gamma
   (typically calm regimes) their hedging sells rallies and buys dips, so intraday moves away
   from fair value revert (Baltussen, Da, Lammers & Martens 2021, "Hedging demand and market
   intraday momentum", JFE; Ni, Pearson & Poteshman 2005 on pinning). Proxy for the regime: the
   mean range of the prior ``lookback`` (20) sessions is below the median range of the prior
   ``regime`` (120) sessions. Between 09:30 and 13:29 CT, the first close at least
   ``stretch_pct`` (25)% of that mean range away from the session VWAP (typical price, volume
   weighted, up to and including the decision bar) is faded: target = distance to that VWAP,
   stop = ``stop_pct`` (15)% of the mean range. One trade per day.
2. ``nr7_breakout`` -- volatility contraction precedes expansion (Crabel 1990, "Day Trading with
   Short Term Price Patterns and Opening Range Breakout"; NR7). Only when the prior session's
   range is strictly the narrowest of the last ``n`` (7): the first close outside the first
   ``or_min`` (30) minutes' range, before 13:00 CT, is traded in the break direction with the stop
   at the opening-range width and the target at ``target_pct`` (200)% of it. One trade per day.
3. ``noise_boundary`` -- Zarattini, Aziz & Barbon 2024, "Beat the Market: An Effective Intraday
   Momentum Strategy for S&P500 ETF (SPY)". sigma(m) = mean |close(m) - open| over the prior
   ``lookback`` (14) sessions at the same minute m. Upper bound = max(open, prior close) +
   ``band_pct`` (100)% sigma, lower = min(open, prior close) - the same (open only when the prior
   close is on another contract). At each half-hour close 09:00..14:30 CT a close outside the
   noise area is entered in its direction, stop ``stop_pct`` (100)% sigma, target ``target_pct``
   (400)% sigma -- a wide "trend day" target, so most winners leave on the timed exit. The paper's
   trailing VWAP stop is not available under the fixed-bracket rule.

Rejected before running: fading the first-hour extreme after a large overnight move (needs
overnight bars ``load_sessions`` does not return, and the gap proxy is the losing gap fade) and
conditional late momentum (a re-cut of an already losing idea).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from math import sqrt
from statistics import mean, median, stdev
from typing import Any

from algua.futures.continuation import SEED, digest
from algua.futures.continuation_real import _peers, _report
from algua.futures.cross_market import MarketPath
from algua.futures.intraday_ideas import Candidate, Params, _neighbours, _session, _t
from algua.futures.market import MinuteBar
from algua.futures.overnight_context import Overnight
from algua.futures.screen_v3 import adr

HISTORY = 200  # prior sessions kept in context; covers the largest regime neighbour (144)
PRIOR_SESSIONS = 60  # prior sessions' full minute bars in context (shared references, no copies)
_TAG = "intraday-search-v1"


@dataclass(frozen=True)
class Summary:
    range: int  # session high - low, ticks
    moves: tuple[int, ...]  # |close(i) - open(0)| per minute, ticks


@dataclass(frozen=True)
class Context:
    prior_close: int | None  # prior cash close on the same contract
    history: tuple[Summary, ...]  # prior loaded sessions, oldest first
    overnight: Overnight | None = None  # Globex trading since the prior cash close (idea ledger)
    markets: dict[str, MarketPath] = field(default_factory=dict)  # same-minute other markets
    sessions: tuple[tuple[MinuteBar, ...], ...] = ()  # prior loaded sessions' bars, oldest first

    @property
    def adr(self) -> float | None:
        """Mean range of the prior 20 sessions in ticks; None without that much history."""
        return adr([s.range for s in self.history])


Bars = Sequence[MinuteBar]
SearchRule = Callable[[Bars, Context, Params], list[Candidate]]


def summarize(bars: Bars) -> Summary:
    first = _t(bars[0].open)
    return Summary(
        max(_t(b.high) for b in bars) - min(_t(b.low) for b in bars),
        tuple(abs(_t(b.close) - first) for b in bars),
    )


def vwap_reversion(bars: Bars, ctx: Context, p: Params) -> list[Candidate]:
    ranges = [s.range for s in ctx.history]
    if len(ranges) < max(p["regime"], p["lookback"]) or p["lookback"] <= 0:
        return []
    scale = mean(ranges[-p["lookback"] :])
    if scale >= median(ranges[-p["regime"] :]):
        return []
    stretch, stop = p["stretch_pct"] * scale / 100, int(p["stop_pct"] * scale / 100)
    pv = volume = 0
    for i, b in enumerate(bars[:300]):
        pv += (_t(b.high) + _t(b.low) + _t(b.close)) * b.volume
        volume += b.volume
        if i < 60 or not volume:
            continue
        dev = _t(b.close) - pv / (3 * volume)
        if abs(dev) >= stretch and abs(dev) >= 4:
            return [Candidate(i, -1 if dev > 0 else 1, stop, int(abs(dev)))]
    return []


def nr7_breakout(bars: Bars, ctx: Context, p: Params) -> list[Candidate]:
    n, span = p["n"], p["or_min"]
    ranges = [s.range for s in ctx.history[-n:]]
    if n < 2 or len(ranges) < n or ranges[-1] >= min(ranges[:-1]) or not 0 < span < 270:
        return []
    high = max(_t(b.high) for b in bars[:span])
    low = min(_t(b.low) for b in bars[:span])
    width = max(high - low, 4)
    target = width * p["target_pct"] // 100
    for i in range(span, 270):
        close = _t(bars[i].close)
        if close > high:
            return [Candidate(i, 1, width, target)]
        if close < low:
            return [Candidate(i, -1, width, target)]
    return []


def noise_boundary(bars: Bars, ctx: Context, p: Params) -> list[Candidate]:
    recent = ctx.history[-p["lookback"] :] if p["lookback"] > 0 else ()
    if len(recent) < p["lookback"] or not recent:
        return []
    first = _t(bars[0].open)
    prior = first if ctx.prior_close is None else ctx.prior_close
    out = []
    for i in range(29, 360, 30):
        sigma = mean(s.moves[i] for s in recent)
        band = p["band_pct"] * sigma / 100
        stop = max(int(p["stop_pct"] * sigma / 100), 4)
        target = max(int(p["target_pct"] * sigma / 100), 4)
        close = _t(bars[i].close)
        if close > max(first, prior) + band:
            out.append(Candidate(i, 1, stop, target))
        elif close < min(first, prior) - band:
            out.append(Candidate(i, -1, stop, target))
    return out


IDEAS: dict[str, tuple[SearchRule, Params, str]] = {
    "vwap_reversion": (
        vwap_reversion,
        {"lookback": 20, "regime": 120, "stretch_pct": 25, "stop_pct": 15},
        "Baltussen, Da, Lammers & Martens 2021 (dealer gamma -> intraday reversal in calm regimes)",
    ),
    "nr7_breakout": (
        nr7_breakout,
        {"n": 7, "or_min": 30, "target_pct": 200},
        "Crabel 1990 NR7 volatility contraction + opening-range breakout",
    ),
    "noise_boundary": (
        noise_boundary,
        {"lookback": 14, "band_pct": 100, "stop_pct": 100, "target_pct": 400},
        "Zarattini, Aziz & Barbon 2024 noise-area intraday momentum (fixed-bracket variant)",
    ),
}


def contexts(
    sessions: dict[date, tuple[MinuteBar, ...]],
    overnight: dict[date, Overnight] | None = None,
    markets: dict[date, dict[str, MarketPath]] | None = None,
) -> dict[date, Context]:
    days = sorted(sessions)
    summaries = [summarize(sessions[d]) for d in days]
    out = {}
    for k, day in enumerate(days):
        before = days[k - 1] if k else None
        same = before is not None and sessions[before][0].contract == sessions[day][0].contract
        prior = _t(sessions[before][-1].close) if same and before else None
        night = (overnight or {}).get(day)
        earlier = tuple(sessions[d] for d in days[max(0, k - PRIOR_SESSIONS) : k])
        out[day] = Context(prior, tuple(summaries[max(0, k - HISTORY) : k]), night,
                           (markets or {}).get(day, {}), earlier)
    return out


def _t_stat(cents: list[int]) -> float | None:
    if len(cents) < 2 or not stdev(cents):
        return None
    return round(mean(cents) / stdev(cents) * sqrt(len(cents)), 2)


def evaluate_search(
    sessions: dict[date, tuple[MinuteBar, ...]],
    split,
    ideas: dict[str, tuple[SearchRule, Params, str]] = IDEAS,
    keep_daily: bool = False,
    overnight: dict[date, Overnight] | None = None,
    markets: dict[date, dict[str, MarketPath]] | None = None,
) -> dict[str, Any]:
    days = sorted(sessions)
    ctx = contexts(sessions, overnight, markets)
    parts = {
        part: [d for d in days if split.partition(d) == part] for part in ("train", "validation")
    }
    peers = {part: _peers(ds) for part, ds in parts.items()}

    def score(name: str, rule: SearchRule, params: Params) -> dict[str, Any]:
        row = digest([_TAG, name, params, SEED])
        out = {}
        for part, ds in parts.items():
            results = {}
            for d in ds:
                bound = ctx[d]

                def adapted(bars, _prior, p, c=bound):
                    return rule(bars, c, p)

                peer = sessions[peers[part][d]]
                results[d] = _session(row, sessions[d], peer, None, adapted, params)
            report = _report(results)
            report["daily_t_stat"] = _t_stat([r["net_cents"] for r in results.values()])
            if keep_daily:
                report["daily_net_cents"] = {
                    d.isoformat(): r["net_cents"] for d, r in results.items()
                }
                report["daily_control_cents"] = {
                    d.isoformat(): r["control_cents"] for d, r in results.items()
                }
            out[part] = report
        return out

    found: dict[str, Any] = {}
    trials = 0
    for name, (rule, base, source) in ideas.items():
        result = score(name, rule, base)
        others = [score(name, rule, n) for n in _neighbours(base)]
        trials += 1 + len(others)
        for part in parts:
            totals = [other[part]["net_usd"] for other in others]
            report = result[part]
            report["neighbours_net_usd"] = totals
            report["plateau"] = (
                sum(v > 0 for v in totals) >= 0.8 * len(totals)
                and median(totals) >= 0.5 * report["net_usd"]
            )
        found[name] = {"source": source, "params": base, "partitions": result}
    return {"ideas": found, "variants_scored": trials}
