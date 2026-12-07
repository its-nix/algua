"""An expanding opposite drift invalidates an initially directional cash auction."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "opening_thesis_overturn",
    "family": "momentum",
    "mechanism": "Traders anchored to the opening auction can update too slowly when later "
    "information persistently contradicts it. An accelerating opposite drift through the "
    "cash open may force those traders to reverse, extending the new direction.",
    "source": "original; sequential thesis invalidation, not continuation of the opening move",
    "params": {"opening_move": 24, "stop": 36, "target": 80},
}


def rule(bars, ctx, p):
    if len(bars) < 75:
        return []
    anchor = _t(bars[0].open)
    opening = _t(bars[29].close) - anchor
    if abs(opening) < p["opening_move"]:
        return []
    side = -1 if opening > 0 else 1
    for i in range(74, min(241, len(bars)), 15):
        moves = [side * (_t(bars[j].close) - _t(bars[j - 15].close))
                 for j in (i - 30, i - 15, i)]
        if not 0 < moves[0] < moves[1] < moves[2]:
            continue
        if side * (_t(bars[i].close) - anchor) >= 0:
            return [Candidate(i, side, p["stop"], p["target"])]
    return []
