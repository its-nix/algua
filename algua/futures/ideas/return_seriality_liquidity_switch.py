"""Detect loss of alternating-price liquidity rather than an absolute volatility shock."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "return_seriality_liquidity_switch",
    "family": "momentum",
    "mechanism": "Liquidity replenishment initially produces alternating returns. A switch "
    "to serially aligned returns without greater total price variation may signal withdrawal "
    "of that replenishment; inventory hedgers then pay to follow the newly persistent direction.",
    "source": "original; lag-one autocovariance transition, not diffuse_information_drift's "
    "path efficiency or shock_followthrough_participation's jump-volume confirmation. "
    "Minute OHLC cannot identify actual replenishment.",
    "params": {"window": 20, "serial_pct": 15, "stop": 36, "target": 80},
}


def rule(bars, ctx, p):
    n = p["window"]
    if n < 3:
        return []
    for i in range(2 * n, min(270, len(bars)), n):
        returns = [
            _t(bars[j].close) - _t(bars[j - 1].close)
            for j in range(i - 2 * n + 1, i + 1)
        ]
        old, new = returns[:n], returns[n:]
        old_energy, new_energy = sum(x * x for x in old), sum(x * x for x in new)
        if min(old_energy, new_energy) <= 0 or new_energy > old_energy:
            continue
        old_cov = sum(a * b for a, b in zip(old[:-1], old[1:], strict=True))
        new_cov = sum(a * b for a, b in zip(new[:-1], new[1:], strict=True))
        if 100 * old_cov > -p["serial_pct"] * old_energy:
            continue
        if 100 * new_cov < p["serial_pct"] * new_energy or sum(new) == 0:
            continue
        return [Candidate(i, 1 if sum(new) > 0 else -1, p["stop"], p["target"])]
    return []
