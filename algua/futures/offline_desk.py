"""One-slot executor for the trusted synthetic MES desk. No broker transport."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from typing import TYPE_CHECKING

from algua.futures.account import AccountMark, Stress, assess
from algua.futures.journal import Bracket, Journal, Leg, Snapshot
from algua.futures.market import (
    MES_TICK_VALUE_CENTS,
    MarketSession,
    MinuteBar,
    closed_minute_cutoff,
)
from algua.futures.proposal import EntryContext, Proposal, validate

if TYPE_CHECKING:
    from algua.futures.signed_fixture import VerifiedDecision

ACCOUNT = "synthetic-mes-b5"
BAR_SOURCE = "trusted-synthetic-b5"
# Ordered fixture membership, with member stop-risk caps in cents.
MemberRoster = tuple[tuple[str, int], ...]
MEMBERS: MemberRoster = (("primary", 2500), ("secondary", 2000))
MAX_MARK_AGE = 60
OPENING_EQUITY = 2_000_000
FIXTURE_MARGIN = 200_000


class EntryBlocked(ValueError):
    def __init__(self, code: str, detail: str, *, incident: dict[str, str] | None = None):
        self.incident = incident
        self.code = code
        super().__init__(detail)


@dataclass(frozen=True)
class Observation:
    snapshot: Snapshot
    at: int
    ticks: int


def validate_members(members: MemberRoster) -> None:
    if not members or len(dict(members)) != len(members):
        raise ValueError("desk roster requires distinct members")
    if any(
        not isinstance(name, str) or not name or type(cap) is not int or cap <= 0
        for name, cap in members
    ):
        raise ValueError("desk roster requires named members with positive integer caps")


def contract_id(session: MarketSession) -> int:
    """Synthetic identifier only. Never an IBKR conId."""
    return int(session.contract.contract_month.replace("-", ""))


def context(member: str, cap: int, bar: MinuteBar) -> EntryContext:
    return EntryContext(bar.contract.symbol, f"{member}/{bar.end.isoformat()}", cap)


def observe(
    journal: Journal,
    session: MarketSession,
    event: Observation,
    now: int,
    *,
    members: MemberRoster = MEMBERS,
    send_close: Callable[[Leg], None] | None = None,
) -> AccountMark:
    """Handle account events and deadline checks independently of worker responses."""
    if journal.account != ACCOUNT:
        raise EntryBlocked("wrong_account", "expected the synthetic desk journal")
    validate_members(members)
    recovery = journal.reconcile(event.snapshot)
    if recovery.problems:
        raise EntryBlocked("unreconciled", ", ".join(recovery.problems))
    if not int(session.opens_at.timestamp()) <= event.at <= now:
        raise EntryBlocked("stale_mark", "account observation outside session or in the future")
    if type(event.ticks) is not int or event.ticks <= 0:
        raise EntryBlocked("invalid_mark", "invalid synthetic MES quote")
    equity = OPENING_EQUITY + journal.marked_pnl({contract_id(session): event.ticks})
    mark = AccountMark(session.trade_date, event.at, equity, 0, 0)
    result = assess(
        journal,
        mark,
        Stress(0, max(cap for _, cap in members), 1000, 120, FIXTURE_MARGIN),
        now=now,
        max_age=MAX_MARK_AGE,
    )
    if "stale" in result.breaches:
        raise EntryBlocked("stale_mark", "stale synthetic account observation")
    if result.breaches:
        detail = ", ".join(result.breaches)
        episode = journal.closeable_episode
        if "daily" in result.observed and episode is not None and send_close is not None:
            leg = journal.force_close(episode)
            incident = {"limit": "daily", "episode": episode, "close_ref": leg.ref}
            try:
                send_close(leg)
            except Exception as exc:
                raise EntryBlocked(
                    "close_send_unknown", detail, incident=incident | {"dispatch": "unknown"}
                ) from exc
            raise EntryBlocked(
                "account_limit", detail, incident=incident | {"dispatch": "awaiting_evidence"}
            )
        raise EntryBlocked("account_limit", detail)
    if now >= session.flat_check.timestamp() and not recovery.quiescent:
        raise EntryBlocked("flat_deadline", "account not quiescent at the flat check")
    return mark


@dataclass(frozen=True)
class Decision:
    member: str | None
    proposal: Proposal | None
    legs: tuple[Leg, ...]
    skipped_priority: tuple[str, ...]


OrderedReplies = tuple[tuple[str, int, bytes], ...]


def ordered_replies(replies: Mapping[str, bytes], members: MemberRoster) -> OrderedReplies:
    validate_members(members)
    if set(replies) != {member for member, _ in members}:
        raise EntryBlocked("missing_proposal", "expected a response from every desk member")
    return tuple((member, cap, bytes(replies[member])) for member, cap in members)


def select_proposal(
    replies: Mapping[str, bytes], contract: str, end: datetime, members: MemberRoster
) -> tuple[str, Proposal] | None:
    """Validate every member before selecting by the fixed desk priority."""
    winner, _ = rank_proposals(ordered_replies(replies, members), contract, end)
    return winner


def rank_proposals(
    ordered: OrderedReplies, contract: str, end: datetime
) -> tuple[tuple[str, Proposal] | None, tuple[str, ...]]:
    candidates = []
    for member, cap, wire in ordered:
        try:
            proposal = validate(wire, EntryContext(contract, f"{member}/{end.isoformat()}", cap))
        except (ValueError, RecursionError) as exc:
            raise EntryBlocked("invalid_proposal", f"{member}: {exc}") from exc
        if proposal.side != "flat":
            candidates.append((member, proposal))
    if not candidates:
        return None, ()
    return candidates[0], tuple(member for member, _ in candidates[1:])


def reserve_bar(
    journal: Journal, close: int, bind_decision: Callable[[], None] | None = None
) -> None:
    # Reserve the entire decision, including flat, busy and failed attempts. A crash
    # may skip a signal but cannot promote a losing member on replay after restart.
    with journal.db:
        journal.db.execute("CREATE TABLE IF NOT EXISTS b5_cursor (id INTEGER PRIMARY KEY, bar INT)")
        changed = journal.db.execute(
            "INSERT INTO b5_cursor VALUES (1,?) ON CONFLICT(id) DO UPDATE SET bar=excluded.bar "
            "WHERE excluded.bar > bar",
            (close,),
        ).rowcount
        if changed and bind_decision is not None:
            bind_decision()
    if not changed:
        raise EntryBlocked("replayed_bar", "decision already consumed or out of order")


def stage_proposal(
    journal: Journal,
    proposal: Proposal,
    session: MarketSession,
    contract: int,
    mark: AccountMark,
    now: int,
    *,
    margin_cents: int,
    bind_episode: Callable[[str], None] | None = None,
) -> tuple[Leg, ...]:
    """Apply the common one-slot stress and dated deadlines to a validated proposal."""
    entry, stop, target = proposal.entry_ticks, proposal.stop_ticks, proposal.target_ticks
    assert entry is not None and stop is not None and target is not None
    try:
        return journal.stage(
            proposal.episode,
            contract,
            1 if proposal.side == "long" else -1,
            mark,
            Stress(1, abs(entry - stop) * MES_TICK_VALUE_CENTS, 1000, 120, margin_cents),
            bind_episode=bind_episode,
            bracket=Bracket(
                entry,
                stop,
                target,
                int(session.entry_expiry.timestamp()),
                int(session.timed_exit.timestamp()),
            ),
            now=now,
            max_age=MAX_MARK_AGE,
        )
    except ValueError as exc:
        raise EntryBlocked("stage_blocked", str(exc)) from exc


async def decide(
    journal: Journal,
    bar: MinuteBar,
    collect: Callable[[], Awaitable[Mapping[str, bytes]]],
    latest: Callable[[], tuple[int, Observation]],
    *,
    members: MemberRoster = MEMBERS,
    send_close: Callable[[Leg], None] | None = None,
    policy: VerifiedDecision | None = None,
) -> Decision:
    """Consume a single closed-bar decision under B4's account lock, before staging."""
    if journal.account != ACCOUNT:
        raise EntryBlocked("wrong_account", "expected the synthetic desk journal")
    session = bar.session
    if (
        bar.source != BAR_SOURCE
        or bar.contract != session.contract
        or not bar.volume
        or bar.source_timestamp != bar.end
    ):
        raise EntryBlocked("invalid_bar", "expected a trusted synthetic selected-contract close")
    close = int(bar.end.timestamp())

    def ready() -> tuple[int, AccountMark]:
        now, event = latest()
        if closed_minute_cutoff(datetime.fromtimestamp(now, UTC)) != bar.end:
            raise EntryBlocked("stale_bar", "decision bar is unclosed or superseded")
        if now >= session.entry_cutoff.timestamp():
            raise EntryBlocked("entry_cutoff", "session entry window closed")
        mark = observe(journal, session, event, now, members=members, send_close=send_close)
        if not (journal.last_recovery and journal.last_recovery.quiescent):
            raise EntryBlocked("exposure", "slot occupied by exposure or working orders")
        return now, mark

    now, _ = latest()
    if closed_minute_cutoff(datetime.fromtimestamp(now, UTC)) < bar.end:
        raise EntryBlocked("stale_bar", "decision minute has not closed")
    reserve_bar(journal, close, (lambda: policy.reserve(journal, bar)) if policy else None)
    ready()
    replies = await collect()
    now, mark = ready()
    if journal.db.execute("SELECT bar FROM b5_cursor WHERE id=1").fetchone() != (close,):
        raise EntryBlocked("replayed_bar", "decision superseded during proposal collection")
    ordered = ordered_replies(replies, members)
    bind_episode = None
    if policy is not None:
        inputs_sha256 = policy.verify_inputs(journal, bar, ordered)
        bind_episode = partial(policy.finish, journal, bar, inputs_sha256=inputs_sha256)
    winner, skipped = rank_proposals(ordered, bar.contract.symbol, bar.end)
    if winner is None:
        if bind_episode is not None:
            with journal.db:
                bind_episode(None)
        return Decision(None, None, (), ())
    member, proposal = winner
    legs = stage_proposal(
        journal,
        proposal,
        session,
        contract_id(session),
        mark,
        now,
        margin_cents=FIXTURE_MARGIN,
        bind_episode=bind_episode,
    )
    return Decision(member, proposal, legs, skipped)
