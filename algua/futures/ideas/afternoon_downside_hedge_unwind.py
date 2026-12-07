"""A recovered morning drawdown can strand intraday protective shorts."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "afternoon_downside_hedge_unwind",
    "family": "flow",
    "mechanism": "Investors adding short index hedges during a morning drawdown may remove "
    "them when the cash auction fully recovers, creating late buy demand. Buy a sustained "
    "afternoon recovery above the open after a material morning loss; this is opposite to "
    "stress-rally resupply and does not predict the close from the opening return.",
    "source": "original; protective-short unwind proxy, actual hedge positions unavailable",
    "params": {"drawdown_min": 48, "accept_minutes": 10, "stop": 32, "target": 56},
}


def rule(bars, ctx, p):
    if len(bars) < 151:
        return []
    opened = _t(bars[0].open)
    morning_low = min(_t(b.low) for b in bars[:150])
    if opened - morning_low < p["drawdown_min"] or _t(bars[149].close) >= opened:
        return []
    count = 0
    for i in range(150, min(345, len(bars))):
        count = count + 1 if _t(bars[i].close) > opened else 0
        if i >= 270 and count >= p["accept_minutes"]:
            return [Candidate(i, 1, p["stop"], p["target"])]
    return []
