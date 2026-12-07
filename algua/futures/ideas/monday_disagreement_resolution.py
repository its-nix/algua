"""Weekend news is traded only after cash participants resolve an initial veto."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "monday_disagreement_resolution",
    "family": "seasonality",
    "mechanism": "Weekend information can leave futures and newly active cash investors in "
    "disagreement. If an initial cash move against the gap is subsequently overturned, delayed "
    "cash allocators may pay to align with the overnight repricing; trade that resolution.",
    "source": "original; two-sided delayed weekend-information assimilation hypothesis, "
    "not the unconditional Monday retail sell backlog or immediate large-gap ratification",
    "params": {"gap_min": 12, "stop": 40, "target": 80},
}


def rule(bars, ctx, p):
    if len(bars) < 31 or ctx.prior_close is None:
        return []
    day = bars[0].start.astimezone(ZoneInfo("America/Chicago")).date()
    if day.weekday() != 0:
        return []
    opening = _t(bars[0].open)
    gap = opening - ctx.prior_close
    if abs(gap) < p["gap_min"] or gap == 0:
        return []
    side = 1 if gap > 0 else -1
    # Initial veto must be observable before searching for its reversal.
    if side * (_t(bars[14].close) - opening) >= 0:
        return []
    for i in range(30, min(150, len(bars))):
        if side * (_t(bars[i].close) - opening) > 0:
            return [Candidate(i, side, p["stop"], p["target"])]
    return []
