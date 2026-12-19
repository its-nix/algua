"""Two attacks on an idea's own trades, for the screen: a coin for its side, and a late decision.

Both replay the trades the idea took (``Score.fills``) and never ask the rule again, so they cost
replays only, and the screen asks for them only when an idea reaches the bar. Both can only kill
(``steps.screen``); the battery that ranked them is in the research logs (2026-12-18, Algovibes).

- Coin flip: every trade keeps its minute, stop, target and exits, and a fair coin picks its side;
  ``DRAWS`` runs from a fixed seed. A trade that did not fill on its own side may fill on the
  other. Each trade is judged alone: the one-position-per-market rule is not replayed per draw.
- Late entry: every trade decided ``k`` minutes later, same stop, target and exits. A trade whose
  new minute has no trade, is past the session or the trade's own exit, is dropped; one past the
  last decision minute does not fill. One position per market at a time, as in ``Scorer.score``.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np

from algua.funnel.engine import Fill, Trade, gross_r, net_r
from algua.funnel.panel import MINUTES
from algua.funnel.score import Score, Scorer

# Measured on the synthetic panel (2026-12-19, 400 sessions, 4 markets, 3,017 trades): 1,000 draws
# take 5 ms; the replays (other side, and three delays) add about a third to a screen's time.
DRAWS = 1_000
COIN_SEED = 20261219
CHUNK = 50  # draws drawn at once, to keep memory small on ideas with many trades
DELAY = 1  # minutes; the screen's check
SHOWN = (5, 15)  # minutes; reported, never a check


@dataclass(frozen=True, eq=False)
class Attacked:
    coin: np.ndarray  # net R over the window of each coin-flip draw
    late: dict[int, float]  # net R over the window with every trade decided k minutes later


Attacks = Callable[[np.ndarray], Attacked]  # the window's sessions -> the attacks on them


def coin_runs(same: np.ndarray, other: np.ndarray) -> np.ndarray:
    """Net R of each of ``DRAWS`` draws, where every trade takes ``same`` or ``other`` on a fair
    coin."""
    rng = np.random.default_rng(COIN_SEED)
    gain, base = np.asarray(other, float) - same, float(np.sum(same))
    out = np.empty(DRAWS)
    for start in range(0, DRAWS, CHUNK):
        k = min(CHUNK, DRAWS - start)
        out[start : start + k] = base + rng.integers(0, 2, (k, len(gain))).astype(float) @ gain
    return out


def sides(scorer: Scorer, score: Score, on: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Each trade of the window, in net R: as taken, and with the other side."""
    row = _rows(scorer, score)
    same, other = [], []
    for col, trade, fill in score.fills:
        if on[col]:
            flipped = replace(trade, side=-trade.side)
            same.append(net_r(trade, fill))
            other.append(net_r(flipped, scorer.replay(row[col], flipped)))
    return np.array(same), np.array(other)


def delayed(scorer: Scorer, score: Score, minutes: int, on: np.ndarray) -> Score:
    """``score``'s trades on the sessions where ``on`` is True, decided ``minutes`` later; its
    control is left at zero. No other session is replayed."""
    row = _rows(scorer, score)
    shape = score.daily.shape
    daily, gross, trades = np.zeros(shape), np.zeros(shape), np.zeros(shape, dtype=int)
    where = {m: k for k, m in enumerate(score.markets)}
    fills: list[tuple[int, Trade, Fill]] = []
    free: dict[tuple[int, str], int] = {}
    for col, trade, _ in score.fills:
        if not on[col]:
            continue
        at = trade.index + minutes
        if at >= MINUTES or (trade.exit_index is not None and trade.exit_index <= at + 1):
            continue
        i, m = row[col], trade.market
        if not scorer.panel.bars[m][i][at, 4] or at + 1 < free.get((col, m), 0):
            continue
        late = replace(trade, index=at)
        fill = scorer.replay(i, late)
        free[(col, m)] = fill.over
        fills.append((col, late, fill))
        daily[where[m], col] += net_r(late, fill)
        gross[where[m], col] += gross_r(late, fill)
        trades[where[m], col] += fill.entry_minute is not None
    return replace(score, daily=daily, gross=gross, control=np.zeros(shape), trades=trades,
                   fills=tuple(fills))


def attack(scorer: Scorer, score: Score, on: np.ndarray) -> Attacked:
    """Both attacks on a real idea's score."""
    late = {k: float(delayed(scorer, score, k, on).total()[on].sum()) for k in (DELAY, *SHOWN)}
    return Attacked(coin_runs(*sides(scorer, score, on)), late)


def _rows(scorer: Scorer, score: Score) -> list[int]:
    row = {d: i for i, d in enumerate(scorer.panel.days)}
    return [row[d] for d in score.days]

