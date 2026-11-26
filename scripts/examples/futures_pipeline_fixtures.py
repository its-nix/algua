"""Offline accounting oracles for synthetic paths. Decisions are supplied by the caller."""

from dataclasses import dataclass
from math import sqrt
from random import Random


@dataclass(frozen=True)
class DecisionPath:
    """One designated policy per replication. Sessions are one-based and inclusive."""

    screened: bool
    first_scale: int | None
    first_null_session: int | None  # None for a persistent edge, 1 for a pure null


def outcomes(paths: list[DecisionPath], horizon: int) -> dict[str, int | float | None]:
    """Summarize designated alternatives separately from other policies in the family."""
    if horizon < 1 or not paths:
        raise ValueError("positive horizon and at least one replication required")
    alternatives = screened_alternatives = true_hits = false_hits = post_decay = 0
    time_at_risk = 0
    for path in paths:
        day, decay = path.first_scale, path.first_null_session
        if decay is not None and decay < 1:
            raise ValueError("invalid truth boundary")
        if day is not None and (not path.screened or not 1 <= day <= horizon):
            raise ValueError("invalid scale event")
        genuine = day is not None and (decay is None or day < decay)
        if decay != 1:
            alternatives += 1
            screened_alternatives += int(path.screened)
            true_hits += int(genuine)
            time_at_risk += day if genuine and day is not None else horizon
        if day is not None and not genuine:
            false_hits += 1
            post_decay += int(decay != 1)
    return {
        "true_promotions": true_hits,
        "false_promotions": false_hits,
        "post_decay_false_promotions": post_decay,
        "unconditional_true_power": true_hits / alternatives if alternatives else None,
        "screen_conditional_true_power": (
            true_hits / screened_alternatives if screened_alternatives else None
        ),
        "no_true_promotion_by_horizon": alternatives - true_hits,
        "restricted_mean_wait_for_true_promotion": (
            time_at_risk / alternatives if alternatives else None
        ),
    }


def family_false_scale_rate(families: list[list[DecisionPath]], horizon: int) -> float:
    """One event per incubation, including families that also promote a true policy."""
    if not families:
        raise ValueError("at least one family required")
    hits = sum(bool(outcomes(family, horizon)["false_promotions"]) for family in families)
    return hits / len(families)


@dataclass(frozen=True)
class Signal:
    member: str
    start: int
    marks: tuple[float, ...]  # cumulative position dollars since entry, one per tick


def replay(
    sessions: list[list[Signal]],
    priority: tuple[str, ...],
    *,
    first_pilot_session: int | None = 1,
    opening: float = 0,
    prior_peak: float = 0,
    halt_loss: float = 1500,
    round_trip: float = 3.70,
    overhead: float = 7.50,
) -> dict[str, float | int | None]:
    """One slot. Tick marks are observable liquidation values before modeled costs."""
    equity, peak = opening, prior_peak
    if prior_peak < opening or halt_loss <= 0 or prior_peak - opening >= halt_loss:
        raise ValueError("fixture must start with an unhalted account")
    drawdown = prior_peak - opening
    halt_day = None
    fills = conflicts = 0
    for day, signals in enumerate(sessions, start=1):
        if first_pilot_session is None or day < first_pilot_session:
            continue
        busy_through = -1
        for signal in sorted(signals, key=lambda s: (s.start, priority.index(s.member))):
            if halt_day is not None:
                break
            if signal.start <= busy_through:
                conflicts += 1
                continue
            if not signal.marks:
                raise ValueError("missing intraday marks")
            fills += 1
            basis = equity
            for mark in signal.marks:
                equity = basis + mark - round_trip
                peak = max(peak, equity)
                drawdown = max(drawdown, peak - equity)
                if peak - equity >= halt_loss:
                    halt_day = day
                    break
            busy_through = signal.start + len(signal.marks) - 1
    return {
        "fills": fills,
        "slot_conflicts": conflicts,
        "halt_session": halt_day,
        "max_drawdown": drawdown,
        "net_dollars": equity - opening - overhead * len(sessions),
    }


def stress_noise(seed: int, sessions: int, *, dependent: bool, inflated: bool) -> list[float]:
    """Centered Gaussian fixture. Five-session blocks share a standardized factor."""
    rng = Random(seed)
    shocks = []
    for i in range(sessions):
        if i % 5 == 0:
            block = rng.gauss(0, 1)
        individual = rng.gauss(0, 1)
        standardized = (block + individual) / sqrt(2) if dependent else individual
        shocks.append((75 if inflated else 50) * standardized)
    return shocks
