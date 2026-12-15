"""What an idea file is written with: ``Candidate`` entries, and their replay on real minutes.

Idea files in ``algua/futures/ideas`` import ``Candidate`` and ``_t`` from here, and their content
hash is their identity (rule 5), so this module keeps its name. Entries are limits at the decision
close through the unchanged H3 simulator (fees, stop slippage, timed exit at 14:55 CT).
"""

from dataclasses import dataclass
from typing import Any

from algua.futures.market import MES_TICK_SIZE
from algua.futures.proposal import Proposal
from algua.futures.simulator import Episode, simulate

Params = dict[str, int]


@dataclass(frozen=True)
class Candidate:
    index: int  # decision bar; entry limit at its close
    side: int  # +1 long, -1 short
    stop: int  # ticks from entry
    target: int  # ticks from entry
    # Optional time exit: the bar index whose open closes the position (or cancels an unfilled
    # entry). It must be at least ``index + 2``; None keeps the fixed bracket to 14:55 CT.
    exit_index: int | None = None
    # Optional managed stop, in ticks: trail the best price since the fill by ``trail``, and move
    # the stop to the entry once the trade is ``breakeven`` ticks in profit. Both are positive.
    trail: int | None = None
    breakeven: int | None = None


def exit_problem(c: Candidate, n_bars: int) -> str | None:
    """Why a candidate's optional exits cannot run, or None. The harness skips such a candidate."""
    if c.exit_index is not None and not c.index + 1 < c.exit_index < n_bars:
        return "exit_index must be index+2..389"
    for name in ("trail", "breakeven"):
        value = getattr(c, name)
        if value is not None and (type(value) is not int or value <= 0):
            return f"{name} must be a positive integer"
    return None


def _t(price: Any) -> int:
    return int(price / MES_TICK_SIZE)


def _replay(row: str, bars, c: Candidate) -> Episode:
    bar = bars[c.index]
    entry = _t(bar.close)
    proposal = Proposal(
        f"{row}/{bar.end.isoformat()}",
        bar.contract.symbol,
        "long" if c.side > 0 else "short",
        entry,
        entry - c.side * c.stop,
        entry + c.side * c.target,
    )
    exit_at = None if c.exit_index is None else bars[c.exit_index].start
    return simulate(row, proposal, bar, bars[c.index + 1 :], exit_at, c.trail, c.breakeven)
