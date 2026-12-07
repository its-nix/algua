"""An expanding move on shrinking participation tests liquidity withdrawal."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "thin_participation_price_escape",
    "family": "momentum",
    "mechanism": "When liquidity suppliers retreat, even shrinking executed volume may "
    "produce accelerating price impact. Remaining urgent traders then chase into the void. "
    "This predicts continuation, opposite the thin-shock reversal hypothesis, without a shock.",
    "source": "original; liquidity-withdrawal hypothesis (volume is not quoted depth)",
    "params": {"block": 15, "move": 16, "stop": 36, "target": 80},
}


def rule(bars, ctx, p):
    n = p["block"]
    for i in range(3 * n, min(270, len(bars)), 5):
        blocks = [bars[i - 3 * n + 1 + k * n : i - 2 * n + 1 + k * n]
                  for k in range(3)]
        volumes = [sum(b.volume for b in block) for block in blocks]
        moves = [_t(block[-1].close) - _t(block[0].open) for block in blocks]
        if min(volumes) <= 0 or abs(moves[-1]) < p["move"]:
            continue
        side = 1 if moves[-1] > 0 else -1
        if not (0 < side * moves[0] < side * moves[1] < side * moves[2]):
            continue
        if volumes[0] > volumes[1] > volumes[2] and volumes[2] * 4 < volumes[0] * 3:
            return [Candidate(i, side, p["stop"], p["target"])]
    return []
