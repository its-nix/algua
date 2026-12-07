"""Fade a shock arriving at a previously observed high-volume rejection price."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "shock_into_absorption_anchor",
    "family": "reversion",
    "mechanism": "A previously high-volume rejected price may reveal a patient reserve "
    "order. A later urgent shock back into that price offers the reserve counterparty's "
    "concession. Unlike local_stop_sweep_reclaim, the reference is an older high-volume "
    "rejection, not a rolling extreme; unlike shock_retest_volume_divergence, it predates "
    "the shock and does not require weak participation on a second shock attempt.",
    "source": "original; OHLCV proxy for a persistent reserve liquidity provider",
    "params": {"shock_ticks": 16, "volume_pct": 200, "stop": 24, "target": 36},
}


def rule(bars, ctx, p):
    anchors = []
    for i in range(30, min(330, len(bars))):
        b = bars[i]
        close, high, low = _t(b.close), _t(b.high), _t(b.low)
        move = close - _t(bars[i - 1].close)
        anchors = [a for a in anchors if i - a[0] <= 90]
        # A close through an anchor invalidates it before any entry is considered.
        anchors = [a for a in anchors if a[1] * (close - a[2]) >= -4]
        if abs(move) >= p["shock_ticks"]:
            side = -1 if move > 0 else 1
            for start, direction, level in reversed(anchors):
                touch = low if side > 0 else high
                if direction == side and i - start >= 10:
                    if abs(touch - level) <= 4 and 0 <= side * (close - level) <= 12:
                        return [Candidate(i, side, p["stop"], p["target"])]
        typical = median(x.volume for x in bars[i - 30 : i])
        width = high - low
        if typical > 0 and b.volume * 100 >= p["volume_pct"] * typical and width >= 12:
            if 3 * (close - low) >= 2 * width and low < _t(b.open):
                anchors.append((i, 1, low))
            elif 3 * (high - close) >= 2 * width and high > _t(b.open):
                anchors.append((i, -1, high))
    return []
