"""Fade a session-record turnover rush at a new extreme without waiting for a lull."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "record_turnover_terminal_rush",
    "family": "reversion",
    "mechanism": "A stop-driven rush at a fresh session extreme can synchronize otherwise "
    "scattered urgent orders. If exceptional turnover represents final capitulation rather "
    "than news, immediate liquidity provision earns their temporary price concession.",
    "source": "original; contemporaneous record-volume capitulation, explicitly no subsequent "
    "volume collapse, recovery confirmation, or falling-impact sequence",
    "params": {"volume_multiple": 3, "stop": 40, "target": 64},
}


def rule(bars, ctx, p):
    for i in range(60, min(301, len(bars))):
        prior = bars[:i]
        typical = median(b.volume for b in bars[i - 30:i])
        bar = bars[i]
        if typical <= 0 or bar.volume < p["volume_multiple"] * typical:
            continue
        if bar.volume <= max(b.volume for b in prior):
            continue
        high, low = max(_t(b.high) for b in prior), min(_t(b.low) for b in prior)
        close = _t(bar.close)
        # A close outside the prior range identifies the urgent side; no future bar is read.
        if close > high:
            return [Candidate(i, -1, p["stop"], p["target"])]
        if close < low:
            return [Candidate(i, 1, p["stop"], p["target"])]
    return []
