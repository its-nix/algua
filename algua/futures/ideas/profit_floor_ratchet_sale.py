"""A high-water-mark floor can force sales while the day is still profitable."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "profit_floor_ratchet_sale",
    "family": "flow",
    "mechanism": "Profit-locking long books may ratchet their equity floor after a morning "
    "gain, then cut exposure when much of that gain is surrendered. Their delayed reductions "
    "can pay shorts even while price remains above yesterday's mark.",
    "source": "original; high-water-mark insurance conjecture, not observed mandates. Unlike "
    "daily_loss_limit_cascade, requires a profitable prior rally and no daily loss; unlike "
    "diagonal_trailing_stop_break, the floor is a fraction of earned profit, not a price slope",
    "params": {"gain": 48, "retain_pct": 40, "stop": 40, "target": 80},
}


def rule(bars, ctx, p):
    prior = ctx.prior_close
    if prior is None or not bars:
        return []
    peak = _t(bars[0].open)
    previous = peak
    for i, bar in enumerate(bars[:330]):
        close = _t(bar.close)
        # Close-based high-water mark avoids assuming an intrabar high happened first.
        peak = max(peak, close)
        gain = peak - prior
        floor = 100 * prior + p["retain_pct"] * gain
        if (i >= 60 and gain >= p["gain"] and close > prior
                and 100 * previous > floor >= 100 * close):
            return [Candidate(i, -1, p["stop"], p["target"])]
        previous = close
    return []
