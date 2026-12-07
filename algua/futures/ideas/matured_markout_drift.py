"""Trade directional repricing shared by both initiating candle cohorts."""

from algua.futures.intraday_ideas import Candidate, _t

META = {
    "id": "matured_markout_drift",
    "family": "momentum",
    "mechanism": "Liquidity suppliers may revise quotes gradually when both buying and selling "
    "cohorts experience subsequent repricing in the same direction. Follow that repricing: "
    "slow quote adjustment, rather than a high-volume shock, is the proposed payer.",
    "source": "original; candle-cohort forward markouts are an OHLCV proxy, not trade signs",
    "params": {"markout": 4, "stop": 32, "target": 72},
}


def rule(bars, ctx, p):
    for i in range(65, min(271, len(bars)), 15):
        cohorts = {1: [], -1: []}
        # Every five-minute markout has already matured at the decision time.
        for j in range(i - 44, i - 4):
            body = _t(bars[j].close) - _t(bars[j].open)
            if body:
                cohorts[1 if body > 0 else -1].append(
                    _t(bars[j + 5].close) - _t(bars[j].close)
                )
        if min(len(x) for x in cohorts.values()) < 8:
            continue
        for side in (1, -1):
            if all(side * sum(x) >= p["markout"] * len(x) for x in cohorts.values()):
                return [Candidate(i, side, p["stop"], p["target"])]
    return []
