"""Historical one-slot replay of trusted synthetic bars and captured member replies.

Models priority, slot occupancy and H3 fills with a healthy fixture account.
Produces no evidence admission or order authority.
"""

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from itertools import pairwise

from algua.futures import offline_desk, simulator
from algua.futures.market import MinuteBar
from algua.futures.offline_desk import EntryBlocked
from algua.futures.simulator import Episode


@dataclass(frozen=True)
class Frame:
    bar: MinuteBar
    # None denotes a price-only minute. An empty response batch is a failed decision.
    replies: tuple[tuple[str, bytes], ...] | None = None

    def __post_init__(self) -> None:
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


def replay(frames: tuple[Frame, ...]) -> Replay:
    """Start flat and replay every captured decision, including failed and busy attempts."""
    bars = tuple(frame.bar for frame in frames)
    if any(a.end >= b.end for a, b in pairwise(bars)):
        raise ValueError("replay bars must be in strictly increasing order")
    if any(
        b.source != offline_desk.BAR_SOURCE
        or b.contract != b.session.contract
        or b.source_timestamp != b.end
        for b in bars
    ):
        raise ValueError("expected trusted synthetic selected-contract bars")
    inputs = [
        (asdict(f.bar), None if f.replies is None else [(m, w.hex()) for m, w in f.replies])
        for f in frames
    ]
    wire = json.dumps(
        (offline_desk.MEMBERS, inputs), default=str, sort_keys=True, separators=(",", ":")
    ).encode()
    attempts = []
    available: datetime | None = None
    for i, frame in enumerate(frames):
        if frame.replies is None:
            continue
        bar = frame.bar
        try:
            if not bar.volume:
                raise EntryBlocked("invalid_bar", "no trades in the decision minute")
            if not bar.session.allows_entry(bar.end):
                raise EntryBlocked("entry_cutoff", "session entry window closed")
            if available is not None and bar.end < available:
                raise EntryBlocked("exposure", "slot occupied")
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
        following = (bars[j] for j in range(i + 1, len(bars)))
        episode = simulator.simulate(member, proposal, bar, following)
        available = episode.terminal_at
        attempts.append(Attempt(bar.end, member, skipped, episode.outcome, episode))
    return Replay(hashlib.sha256(wire).hexdigest(), simulator.VERSION, tuple(attempts))
