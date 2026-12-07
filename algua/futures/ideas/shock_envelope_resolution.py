"""Wait for a large two-sided shock's uncertainty envelope to resolve."""

from statistics import median

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "shock_envelope_resolution",
    "family": "breakout",
    "mechanism": "A large two-sided shock leaves participants uncertain about price rather "
    "than establishing a directional impulse. After several contained closes, an escape "
    "can force sidelined price-sensitive orders to chase the resolved direction.",
    "source": "original; two-sided shock resolution, not immediate shock followthrough "
    "or low-volatility opening-range expansion",
    "params": {"shock_multiple": 3, "contain_minutes": 5, "stop": 36, "target": 80},
}


def rule(bars, ctx, p):
    signals = []
    for j in range(30, min(len(bars), 250)):
        b = bars[j]
        hi, lo = _t(b.high), _t(b.low)
        typical = median(_t(x.high) - _t(x.low) for x in bars[j - 30:j])
        width = hi - lo
        if width < max(16, p["shock_multiple"] * typical):
            continue
        if 2 * abs(_t(b.close) - _t(b.open)) > width:
            continue
        end = j + p["contain_minutes"]
        if end >= len(bars):
            break
        if any(not lo <= _t(x.close) <= hi for x in bars[j + 1:end + 1]):
            continue
        for i in range(end + 1, min(j + 31, len(bars), 300)):
            c = _t(bars[i].close)
            side = 1 if c > hi else -1 if c < lo else 0
            if side:
                signals.append(Candidate(i, side, p["stop"], p["target"]))
                break
    return [min(signals, key=lambda c: c.index)] if signals else []
