"""Run one idea file on invented sessions, so an author can test a rule without licensed data."""

from dataclasses import replace
from typing import Any

from algua.futures import cross_market
from algua.futures.idea_ledger import discover
from algua.futures.intraday_ideas import Candidate, exit_problem
from algua.futures.intraday_search import PRIOR_SESSIONS, Context, Summary, summarize
from algua.futures.overnight_context import synthetic as synthetic_overnight
from algua.futures.synthetic_sessions import synthetic_sessions


def check(hid: str) -> dict[str, Any]:
    """Run one idea on invented sessions and validate its candidates. No performance output."""
    module = discover()[hid]
    sessions = synthetic_sessions()
    days = sorted(sessions)
    summaries = [summarize(sessions[d]) for d in days]
    emitted, stops = 0, set()
    for k, day in enumerate(days):
        bars = sessions[day]
        prior = int(sessions[days[k - 1]][-1].close * 4) if k else None
        # Every fourth invented day has no overnight trade, so rules must handle None.
        night = None if k % 4 == 3 else synthetic_overnight(bars, k)
        # Every fifth invented day lacks ZN, so rules must handle an absent market.
        others = {m: p for m, p in cross_market.synthetic(k).items() if k % 5 != 4 or m != "ZN"}
        earlier = tuple(sessions[d] for d in days[max(0, k - PRIOR_SESSIONS):k])
        ctx = Context(prior, tuple(summaries[max(0, k - 200):k]), night, others, earlier)
        for c in module.rule(bars, ctx, dict(module.META["params"])):
            if not isinstance(c, Candidate) or not 0 <= c.index < len(bars) - 1:
                raise ValueError(f"bad candidate {c!r}")
            if c.side not in (1, -1) or c.stop <= 0 or c.target <= 0:
                raise ValueError(f"bad candidate {c!r}")
            if problem := exit_problem(c, len(bars)):
                raise ValueError(f"bad candidate {c!r}: {problem}")
            emitted += 1
            stops.add(c.stop)
        # The same day after a history twice as volatile: a stop that never moves is fixed ticks.
        wide = tuple(Summary(2 * s.range, s.moves) for s in ctx.history)
        stops |= {c.stop for c in
                  module.rule(bars, replace(ctx, history=wide), dict(module.META["params"]))}
    missing = [k for k in ("family", "mechanism", "source", "params") if k not in module.META]
    if missing or not all(isinstance(v, int) for v in module.META["params"].values()):
        raise ValueError(f"META incomplete or non-integer params: {missing}")
    if module.META.get("regime") not in (None, "calm", "volatile"):
        raise ValueError("META regime must be 'calm' or 'volatile'")
    if emitted > 1 and len(stops) == 1:
        raise ValueError(f"stop is always {stops.pop()} ticks: size it as a share of ctx.adr")
    return {"id": hid, "synthetic_sessions": len(days), "candidates_emitted": emitted, "ok": True}
