"""Similar-volume up/down minutes reveal an asymmetric replenishment cost."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "paired_impact_asymmetry",
    "family": "flow",
    "mechanism": "If comparable-volume buying minutes move price much farther than selling "
    "minutes (or vice versa), passive liquidity may be thinner on that side. Traders with "
    "unfinished demand pay further impact after a counter-direction minute offers entry.",
    "source": "original; matched total-volume directional impact proxy, not signed trade flow",
    "params": {"window": 40, "ratio_pct": 180, "stop": 28, "target": 56},
}


def rule(bars, ctx, p):
    n = p["window"]
    if n < 4:
        return []
    for i in range(n, min(300, len(bars)), 5):
        sample = bars[i - n:i]
        typical = median(b.volume for b in sample)
        if typical <= 0:
            continue
        up, down = [], []
        for b in sample:
            if not typical / 2 <= b.volume <= 2 * typical:
                continue
            move = _t(b.close) - _t(b.open)
            if move > 0:
                up.append(move / b.volume)
            elif move < 0:
                down.append(-move / b.volume)
        if min(len(up), len(down)) < 5:
            continue
        buying, selling = median(up), median(down)
        side = 1 if buying * 100 >= selling * p["ratio_pct"] else 0
        if selling * 100 >= buying * p["ratio_pct"]:
            side = -1
        pullback = _t(bars[i].close) - _t(bars[i].open)
        if side and side * pullback < 0:
            return [Candidate(i, side, p["stop"], p["target"])]
    return []
