"""Follow an accepted intraday information step, not an opening-range break."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "calm_information_step",
    "family": "volatility",
    "mechanism": "After subdued realized ranges, a high-participation intraday repricing "
    "can leave slow portfolios underadjusted. Follow only if the new price survives five "
    "minutes, seeking their delayed demand rather than fading a low-volume shock.",
    "source": "original; gradual response to an unscheduled information shock",
    "params": {"history": 60, "shock_pct": 20, "volume_pct": 150, "stop": 28, "target": 60},
}


def rule(bars, ctx, p):
    if len(ctx.history) < p["history"]:
        return []
    scale = median(s.range for s in ctx.history[-p["history"] :])
    if scale <= 0 or median(s.range for s in ctx.history[-5:]) > scale:
        return []
    for i in range(64, min(270, len(bars))):
        # Five-minute shock ends five minutes before the decision.
        shock = bars[i - 9 : i - 4]
        before = bars[i - 29 : i - 9]
        move = _t(shock[-1].close) - _t(shock[0].open)
        if abs(move) < max(16, scale * p["shock_pct"] / 100):
            continue
        base_volume = sum(b.volume for b in before)
        if base_volume <= 0 or sum(b.volume for b in shock) * 400 < (
            base_volume * p["volume_pct"]
        ):
            continue
        side = 1 if move > 0 else -1
        origin = _t(shock[0].open)
        if all(side * (_t(b.close) - origin) >= abs(move) * 3 / 4 for b in bars[i - 4 : i + 1]):
            return [Candidate(i, side, p["stop"], p["target"])]
    return []
