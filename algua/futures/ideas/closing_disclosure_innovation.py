"""Trade new closing pressure, not the morning return; only four minutes remain."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "closing_disclosure_innovation",
    "family": "flow",
    "mechanism": "Closing-auction participants with inelastic benchmark orders can reveal "
    "new directional demand around 15:50 ET. Futures arbitrageurs transmitting that demand "
    "may pay a short continuation after the first disclosure-minute displacement.",
    "source": "Original price proxy; NYSE closing auction imbalance publication begins "
    "15:50 ET (NYSE closing auction trading information); no imbalance feed is observed.",
    "params": {"move_min": 4, "stop": 12, "target": 20},
}


def rule(bars, ctx, p):
    i = 380  # 14:50-14:51 CT, strictly after the 15:50 ET publication boundary.
    if len(bars) <= i:
        return []
    move = _t(bars[i].close) - _t(bars[i].open)
    high = max(_t(b.high) for b in bars[375:i])
    low = min(_t(b.low) for b in bars[375:i])
    close = _t(bars[i].close)
    if move >= p["move_min"] and close > high:
        return [Candidate(i, 1, p["stop"], p["target"])]
    if move <= -p["move_min"] and close < low:
        return [Candidate(i, -1, p["stop"], p["target"])]
    return []
