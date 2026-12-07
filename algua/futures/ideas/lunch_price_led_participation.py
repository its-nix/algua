"""Signed returns predicting subsequent participation, not volume leading price."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "lunch_price_led_participation",
    "family": "flow",
    "mechanism": "Price-sensitive execution schedules may accelerate after adverse price moves. "
    "During lunch, buy-side or sell-side urgency revealed by signed returns predicting the next "
    "block's volume increase may pay suppliers before the remaining reactive orders arrive.",
    "source": "original; unlike participation_leads_displacement, price leads volume and the "
    "sign comes from response asymmetry, not the net trend; parent orders are unobserved",
    "params": {"feedback_pct": 35, "stop": 36, "target": 72},
}


def rule(bars, ctx, p):
    for i in range(164, min(270, len(bars)), 15):
        blocks = [bars[i - 59 + 5 * k:i - 54 + 5 * k] for k in range(12)]
        volumes = [sum(b.volume for b in block) for block in blocks]
        returns = [_t(block[-1].close) - _t(block[0].open) for block in blocks]
        # Center volume changes: the usual lunch decline alone is not evidence.
        changes = [volumes[k + 1] - volumes[k] for k in range(11)]
        total = sum(changes)
        products = [returns[k] * (11 * changes[k] - total) for k in range(11)]
        gross, feedback = sum(abs(x) for x in products), sum(products)
        if gross == 0 or 100 * abs(feedback) < p["feedback_pct"] * gross:
            continue
        # Require both directions in the estimation sample, not a pure trend fit.
        if min(sum(r > 0 for r in returns[:-1]), sum(r < 0 for r in returns[:-1])) < 3:
            continue
        side = 1 if feedback > 0 else -1
        return [Candidate(i, side, p["stop"], p["target"])]
    return []
