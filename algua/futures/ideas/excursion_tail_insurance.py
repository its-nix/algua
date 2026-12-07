"""Distinguish routine large moves from a history dominated by rare tail days."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "excursion_tail_insurance",
    "family": "volatility",
    "mechanism": "When typical sessions already consume most of the historical upper-tail "
    "excursion, broad repricing may force benchmark followers to chase. When comparable "
    "risk estimates instead come from isolated tail days, defensive hedgers may overpay "
    "for an ordinary large move, offering a fade premium.",
    "source": "original; historical cross-session tail concentration, not a current-bar jump",
    "params": {"history": 60, "tail_ratio_pct": 220, "move_pct": 100,
               "stop": 40, "target": 80},
}


def rule(bars, ctx, p):
    i = 119
    if len(bars) <= i or len(ctx.history) < p["history"]:
        return []
    sample = ctx.history[-p["history"]:]
    if any(len(s.moves) <= i for s in sample):
        return []
    moves = sorted(s.moves[i] for s in sample)
    typical = median(moves)
    if typical < 8:
        return []
    tail = moves[(9 * (len(moves) - 1)) // 10]
    ratio = 100 * tail / typical
    if abs(ratio - p["tail_ratio_pct"]) < 20:
        return []
    move = _t(bars[i].close) - _t(bars[0].open)
    if abs(move) < max(24, typical * p["move_pct"] / 100):
        return []
    side = (1 if move > 0 else -1) * (1 if ratio < p["tail_ratio_pct"] else -1)
    return [Candidate(i, side, p["stop"], p["target"])]
