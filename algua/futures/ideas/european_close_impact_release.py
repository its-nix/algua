"""Release of temporary cross-market hedging pressure after London's cash close."""

from zoneinfo import ZoneInfo

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "european_close_impact_release",
    "family": "flow",
    "mechanism": "European benchmark execution can temporarily displace US futures used "
    "as liquid cross-market hedges. After the European cash-close deadline passes, "
    "liquidity suppliers may earn the reversal of that concentrated hedge pressure.",
    "source": "Original cross-market impact hypothesis; London Stock Exchange regular "
    "cash close 16:30 Europe/London. Timezone conversion handles differing US/UK DST weeks.",
    "params": {"move_min": 16, "stop": 24, "target": 40},
}


def rule(bars, ctx, p):
    for i, b in enumerate(bars):
        local = b.end.astimezone(ZoneInfo("Europe/London"))
        if local.hour != 16 or local.minute != 35 or i < 20:
            continue
        # 16:15-16:30 displacement, then five minutes for the auction to complete.
        move = _t(bars[i - 5].close) - _t(bars[i - 20].close)
        after = _t(b.close) - _t(bars[i - 5].close)
        if abs(move) < p["move_min"] or move * after >= 0:
            return []
        if abs(after) >= abs(move):
            return []  # The entire displacement has already unwound.
        return [Candidate(i, -1 if move > 0 else 1, p["stop"], p["target"])]
    return []
