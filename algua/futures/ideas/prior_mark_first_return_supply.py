"""First cash return to the prior mark tests latent breakeven exit demand."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "prior_mark_first_return_supply",
    "family": "reversion",
    "mechanism": "Prior-mark inventory holders who endured a sustained adverse cash "
    "excursion may exit at breakeven on the first return. Supply from those underwater "
    "holders can reject the mark; trade away only after that first touch fails to hold.",
    "source": "original; first-return breakeven supply after cash separation, unlike "
    "repeated prior-mark recross anchoring or buying a gap fade toward the mark",
    "params": {"separation": 24, "residence": 40, "rejection": 8, "stop": 28, "target": 56},
}


def rule(bars, ctx, p):
    mark = ctx.prior_close
    if mark is None:
        return []
    side = count = 0
    armed = touched = False
    touch_index = 0
    for i, bar in enumerate(bars[:300]):
        c, h, lo = _t(bar.close), _t(bar.high), _t(bar.low)
        if not armed:
            current = 1 if lo > mark else -1 if h < mark else 0
            count = count + 1 if current and current == side else int(current != 0)
            side = current
            if count >= p["residence"] and abs(c - mark) >= p["separation"]:
                armed = True
            continue
        if not touched:
            if (side == 1 and lo <= mark) or (side == -1 and h >= mark):
                touched, touch_index = True, i
            else:
                continue
        if side * (c - mark) <= -p["rejection"] or i - touch_index > 10:
            return []
        if side * (c - mark) >= p["rejection"]:
            return [Candidate(i, side, p["stop"], p["target"])]
    return []
