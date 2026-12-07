"""Daily leverage reset demand is convex in leverage, not an opening-return forecast."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "leveraged_reset_pressure",
    "family": "flow",
    "mechanism": "Daily leveraged and inverse equity funds must restore exposure near the "
    "close; L*(L-1) makes both groups buy after market gains and sell after losses. "
    "On large close-to-current returns their price-insensitive resets may pay futures suppliers.",
    "source": "Cheng and Madhavan (2009), The Dynamics of Leveraged and Inverse "
    "Exchange-Traded Funds; original MES proxy without fund assets or actual hedge demand.",
    "params": {"return_bps": 50, "stop": 32, "target": 64},
}


def rule(bars, ctx, p):
    i = 339  # Decision at 14:10 CT, leaving 45 minutes for reset execution.
    if len(bars) <= i or ctx.prior_close is None or ctx.prior_close <= 0:
        return []
    move = _t(bars[i].close) - ctx.prior_close
    if abs(move) * 10000 < p["return_bps"] * ctx.prior_close or move == 0:
        return []
    return [Candidate(i, 1 if move > 0 else -1, p["stop"], p["target"])]
