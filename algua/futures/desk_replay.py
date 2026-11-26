"""Historical one-slot replay of trusted synthetic bars and captured member replies.

Models priority, slot occupancy and H3 fills with a healthy fixture account.
Produces no evidence admission or order authority.
"""

import hashlib
import json
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from itertools import pairwise

from algua.futures import offline_desk, simulator
from algua.futures.market import MinuteBar, closed_minute_cutoff
from algua.futures.offline_desk import EntryBlocked
from algua.futures.simulator import Episode


@dataclass(frozen=True)
class Frame:
    bar: MinuteBar
    # None denotes a price-only minute. An empty response batch is a failed decision.
    replies: tuple[tuple[str, bytes], ...] | None = None

    # When the complete batch was available. Legacy synthetic decisions assume
    # instantaneous collection at close; a price-only minute has no decision clock.
    available_at: datetime | None = None

    def __post_init__(self) -> None:
        observed = self.available_at
        if observed is None and self.replies is not None:
            observed = self.bar.end
        if observed is not None:
            if observed.utcoffset() is None:
                raise ValueError("decision availability requires an explicit timezone")
            object.__setattr__(self, "available_at", observed.astimezone(UTC))
        if self.replies is not None:
            frozen = tuple((member, bytes(wire)) for member, wire in self.replies)
            if len(dict(frozen)) != len(frozen):
                raise ValueError("duplicate member in replay input")
            object.__setattr__(self, "replies", frozen)


@dataclass(frozen=True)
class Attempt:
    close: datetime
    member: str | None
    skipped_priority: tuple[str, ...]
    outcome: str
    episode: Episode | None = None


@dataclass(frozen=True)
class Replay:
    input_sha256: str
    simulator_version: str
    attempts: tuple[Attempt, ...]


def _trusted(bar: MinuteBar) -> bool:
    return (
        bar.source == offline_desk.BAR_SOURCE
        and bar.contract == bar.session.contract
        and bar.source_timestamp == bar.end
    )


def _episode_prices(bars: tuple[MinuteBar, ...], start: int) -> Iterator[MinuteBar]:
    for index in range(start, len(bars)):
        bar = bars[index]
        if not _trusted(bar):
            raise ValueError("episode price requires a trusted synthetic selected-contract bar")
        yield bar


def replay(frames: tuple[Frame, ...]) -> Replay:
    """Start flat and replay every captured decision, including failed and busy attempts."""
    bars = tuple(frame.bar for frame in frames)
    if any(a.end >= b.end for a, b in pairwise(bars)):
        raise ValueError("replay bars must be in strictly increasing order")
    priority = {member: rank for rank, (member, _) in enumerate(offline_desk.MEMBERS)}
    inputs = []
    for frame in frames:
        wires = None
        if frame.replies is not None:
            # Unknown members still bind their exact bytes, after all known members.
            ordered = sorted(
                frame.replies, key=lambda item: (priority.get(item[0], len(priority)), item[0])
            )
            wires = [(member, wire.hex()) for member, wire in ordered]
        inputs.append((asdict(frame.bar), frame.available_at, wires))
    wire = json.dumps(
        (offline_desk.MEMBERS, inputs), default=str, sort_keys=True, separators=(",", ":")
    ).encode()
    attempts = []
    slot_free_at: datetime | None = None
    for i, frame in enumerate(frames):
        if frame.replies is None:
            if not _trusted(frame.bar):
                raise ValueError("expected a trusted synthetic selected-contract price bar")
            continue
        bar = frame.bar
        try:
            if not _trusted(bar) or not bar.volume:
                raise EntryBlocked(
                    "invalid_bar", "expected a trusted traded selected-contract close"
                )
            observed = frame.available_at
            assert observed is not None
            if observed < bar.end:
                raise EntryBlocked("stale_bar", "decision minute has not closed")
            # This fixture starts collection at close, subject to the executor's
            # initial gates. A busy or cutoff decision never waits for replies.
            if not bar.session.allows_entry(bar.end):
                raise EntryBlocked("entry_cutoff", "session entry window closed")
            if slot_free_at is not None and bar.end < slot_free_at:
                raise EntryBlocked("exposure", "slot occupied")
            if closed_minute_cutoff(observed) != bar.end:
                raise EntryBlocked("stale_bar", "decision superseded during collection")
            winner, skipped = offline_desk.rank_proposals(
                offline_desk.ordered_replies(dict(frame.replies)), bar.contract.symbol, bar.end
            )
        except EntryBlocked as exc:
            attempts.append(Attempt(bar.end, None, (), exc.code))
            continue
        if winner is None:
            attempts.append(Attempt(bar.end, None, (), "flat"))
            continue
        member, proposal = winner
        following = _episode_prices(bars, i + 1)
        episode = simulator.simulate(member, proposal, bar, following)
        slot_free_at = episode.terminal_at
        attempts.append(Attempt(bar.end, member, skipped, episode.outcome, episode))
    return Replay(hashlib.sha256(wire).hexdigest(), simulator.VERSION, tuple(attempts))
