"""What an idea rule sees besides its own session: prior sessions, the overnight and other markets.

``contexts`` builds one ``Context`` per cash session from earlier sessions only. The idea engine and
the blind judge both call it, so a rule sees the same inputs in research and in the exam (rule 10).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date

from algua.futures.cross_market import MarketPath
from algua.futures.intraday_ideas import Candidate, Params, _t
from algua.futures.market import MinuteBar
from algua.futures.overnight_context import Overnight
from algua.futures.screen_v3 import adr

HISTORY = 200  # prior sessions kept in context; covers the largest regime neighbour (144)
PRIOR_SESSIONS = 60  # prior sessions' full minute bars in context (shared references, no copies)


@dataclass(frozen=True)
class Summary:
    range: int  # session high - low, ticks
    moves: tuple[int, ...]  # |close(i) - open(0)| per minute, ticks


@dataclass(frozen=True)
class Context:
    prior_close: int | None  # prior cash close on the same contract
    history: tuple[Summary, ...]  # prior loaded sessions, oldest first
    overnight: Overnight | None = None  # Globex trading since the prior cash close (idea ledger)
    markets: dict[str, MarketPath] = field(default_factory=dict)  # same-minute other markets
    sessions: tuple[tuple[MinuteBar, ...], ...] = ()  # prior loaded sessions' bars, oldest first

    @property
    def adr(self) -> float | None:
        """Mean range of the prior 20 sessions in ticks; None without that much history."""
        return adr([s.range for s in self.history])


Bars = Sequence[MinuteBar]
SearchRule = Callable[[Bars, Context, Params], list[Candidate]]


def summarize(bars: Bars) -> Summary:
    first = _t(bars[0].open)
    return Summary(
        max(_t(b.high) for b in bars) - min(_t(b.low) for b in bars),
        tuple(abs(_t(b.close) - first) for b in bars),
    )


def contexts(
    sessions: dict[date, tuple[MinuteBar, ...]],
    overnight: dict[date, Overnight] | None = None,
    markets: dict[date, dict[str, MarketPath]] | None = None,
) -> dict[date, Context]:
    days = sorted(sessions)
    summaries = [summarize(sessions[d]) for d in days]
    out = {}
    for k, day in enumerate(days):
        before = days[k - 1] if k else None
        same = before is not None and sessions[before][0].contract == sessions[day][0].contract
        prior = _t(sessions[before][-1].close) if same and before else None
        night = (overnight or {}).get(day)
        earlier = tuple(sessions[d] for d in days[max(0, k - PRIOR_SESSIONS) : k])
        out[day] = Context(prior, tuple(summaries[max(0, k - HISTORY) : k]), night,
                           (markets or {}).get(day, {}), earlier)
    return out
