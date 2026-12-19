"""What idea writers may know about the markets: costs and movement, 2010 to 2018 only."""

from typing import Any

import numpy as np

from algua.funnel.engine import Fill, cost_ticks
from algua.funnel.fixes import BLOCKS
from algua.funnel.score import Scorer
from algua.funnel.steps import EARLY
from algua.markets.specs import TRADED


def facts(scorer: Scorer) -> dict[str, dict[str, Any]]:
    """Per market, as percent of its 20-day average daily range.

    ``cost``: one round trip in main hours with a slipped exit. ``range``: the high-low range of
    each part of the session. ``carry``: how often a part moves the same way as the one before it.
    """
    out: dict[str, dict[str, Any]] = {}
    for market in TRADED:
        daily = scorer.daily[market]
        ranges: dict[str, list[float]] = {b: [] for b in BLOCKS}
        moves: dict[str, list[int]] = {b: [] for b in BLOCKS}
        adrs = []
        for n, row in enumerate(daily.at):
            if not EARLY[0] <= scorer.panel.days[row] < EARLY[1] or not daily.adr[n] > 0:
                continue
            adrs.append(float(daily.adr[n]))
            bars = np.asarray(scorer.panel.bars[market][row])
            for name, (first, last) in BLOCKS.items():
                part = bars[first:last]
                part = part[part[:, 4] > 0]
                quiet = not len(part)
                ranges[name].append(0.0 if quiet else float(
                    part[:, 1].max() - part[:, 2].min()) / adrs[-1])
                moves[name].append(0 if quiet else int(np.sign(part[-1, 3] - part[0, 0])))
        if not adrs:
            raise ValueError(f"{market}: the panel has no early years")
        main = (TRADED[market].main[0] - 17 * 60) % (24 * 60)
        cost = cost_ticks(market, Fill("stop", 0, 0, 0, main, 0), "limit")
        names = list(BLOCKS)
        out[market] = {
            "cost": round(100 * cost / float(np.median(adrs)), 2),
            "range": {b: round(100 * float(np.mean(r))) for b, r in ranges.items()},
            "carry": {b: _agree(moves[a], moves[b]) for a, b in zip(names, names[1:],
                                                                    strict=False)}}
    return out


def _agree(a: list[int], b: list[int]) -> int:
    both = [x == y for x, y in zip(a, b, strict=True) if x and y]
    return round(100 * sum(both) / len(both)) if both else 50
