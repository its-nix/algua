"""An occupied coarse strike, rather than a calendar-expiry value anchor."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "closing_strike_residence",
    "family": "flow",
    "mechanism": "If repeated residence around a coarse option strike marks locally long "
    "dealer gamma, late directional takers pay hedgers opposing displacement from it. "
    "Trade back toward that frozen strike, not through a round-number stop barrier.",
    "source": "Original proxy inspired by Ni, Pearson and Poteshman (2005), expiration "
    "price effects; neither option inventory nor a daily pinning effect is observed.",
    "params": {"distance": 16, "residence_pct": 35, "stop": 28},
}


def rule(bars, ctx, p):
    if len(bars) <= 330:
        return []
    # 25 index points = 100 MES ticks: fixed economic strike grid, not a fitted level.
    anchor = ((_t(bars[299].close) + 50) // 100) * 100
    occupied = sum(abs(_t(b.close) - anchor) <= 12 for b in bars[270:330])
    if occupied * 100 < p["residence_pct"] * 60:
        return []
    for i in range(330, min(370, len(bars))):
        displacement = _t(bars[i].close) - anchor
        if p["distance"] <= abs(displacement) <= 40:
            return [Candidate(i, -1 if displacement > 0 else 1, p["stop"], abs(displacement))]
    return []
