"""Distinguish participation preceding movement from participation chasing movement."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "participation_leads_displacement",
    "family": "flow",
    "mechanism": "A parent order may first increase participation and only later force a "
    "price concession as liquidity is consumed. Join when volume innovations consistently "
    "lead absolute price changes rather than follow them; this separates latent execution "
    "demand from reactive volume chasing a shock.",
    "source": "original; lag asymmetry in total volume, not observed signed parent orders",
    "params": {"lead_pct": 15, "move": 32, "stop": 36, "target": 72},
}


def rule(bars, ctx, p):
    for i in range(89, min(300, len(bars)), 15):
        blocks = [bars[i - 59 + 5 * k : i - 54 + 5 * k] for k in range(12)]
        volume = [sum(b.volume for b in block) for block in blocks]
        change = [_t(block[-1].close) - _t(block[0].open) for block in blocks]
        dv = [volume[k] - volume[k - 1] for k in range(1, 12)]
        da = [abs(change[k]) - abs(change[k - 1]) for k in range(1, 12)]
        norm = sum(abs(dv[k] * da[k + 1]) + abs(da[k] * dv[k + 1])
                   for k in range(10))
        lead = sum(dv[k] * da[k + 1] - da[k] * dv[k + 1] for k in range(10))
        move = sum(change)
        if norm <= 0 or 100 * lead < p["lead_pct"] * norm or abs(move) < p["move"]:
            continue
        # Demand must still be acting in the same direction, not merely a historical lead.
        if change[-1] * move > 0 and 2 * abs(move) >= sum(abs(x) for x in change):
            return [Candidate(i, 1 if move > 0 else -1, p["stop"], p["target"])]
    return []
