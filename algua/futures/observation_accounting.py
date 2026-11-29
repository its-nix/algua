"""Session accounting for the nine-minute synthetic observation fixture."""

from dataclasses import asdict

from algua.futures import offline_desk, simulator
from algua.futures.desk_replay import Attempt
from algua.futures.market import closed_minute_cutoff
from algua.futures.member_observation import Batch
from algua.futures.proposal import validate

# Scheduled-day assumption from the synthetic pipeline protocol ($150 / 20 sessions).
SCHEDULED_OVERHEAD_CENTS = 750
# Capture identity for the allocation rule in session_accounting.
SCHEDULED_OVERHEAD_POLICY = "outside_account_once_per_scheduled_session_in_desk_net_and_incubation"


def session_accounting(
    batches: tuple[Batch, ...],
    attempts: tuple[Attempt, ...],
    *,
    members: offline_desk.MemberRoster,
    desk_complete: bool | None = None,
) -> dict:
    """Score each timely member signal, including proposals the healthy desk skipped."""
    bars = tuple(batch.bar for batch in batches)
    caps = dict(members)
    episodes = []
    complete = True
    desk_before_overhead = 0
    for i, (batch, attempt) in enumerate(zip(batches, attempts, strict=True)):
        bar = batch.bar
        if attempt.episode is not None:
            desk_before_overhead += int(attempt.episode.net_dollars * 100)
        if closed_minute_cutoff(batch.available_at) != bar.end:
            complete = False
        for reply in batch.members:
            if not reply.complete or reply.stdout is None:
                complete = False
                continue
            if closed_minute_cutoff(reply.available_at) != bar.end:
                complete = False
                continue
            try:
                proposal = validate(
                    reply.stdout, offline_desk.context(reply.member, caps[reply.member], bar)
                )
            except (ValueError, RecursionError):
                complete = False
                continue
            if not bar.volume or not bar.session.allows_entry(bar.end) or proposal.side == "flat":
                continue
            if reply.member == attempt.member:
                episode = attempt.episode
                assert episode is not None
                disposition = "selected"
            else:
                disposition = (
                    "priority" if reply.member in attempt.skipped_priority else attempt.outcome
                )
                try:
                    episode = simulator.simulate(reply.member, proposal, bar, bars[i + 1 :])
                except simulator.IncompleteEpisode as exc:
                    complete = False
                    episode = None
                    entry, fees = exc.entry, exc.fees
            if episode is not None:
                entry, fees = episode.entry, episode.fees
            episodes.append(
                {
                    "member": reply.member,
                    "episode": proposal.episode,
                    "side": proposal.side,
                    "desk": disposition,
                    "outcome": episode.outcome if episode else "incomplete",
                    "entry": asdict(entry) if entry else None,
                    "exit": asdict(episode.exit) if episode and episode.exit else None,
                    "gross_cents": int(episode.gross_dollars * 100) if episode else None,
                    "fee_cents": int(fees * 100),
                    "net_cents": int(episode.net_dollars * 100) if episode else None,
                }
            )
    if desk_complete is None:
        desk_complete = complete
    return {
        "trade_date": bars[0].session.trade_date.isoformat(),
        "complete": complete,
        "modeled_member_episodes": episodes,
        "desk_before_overhead_cents": desk_before_overhead if desk_complete else None,
        "scheduled_desk_overhead_cents": SCHEDULED_OVERHEAD_CENTS,
        "executable_desk_net_cents": (
            desk_before_overhead - SCHEDULED_OVERHEAD_CENTS if desk_complete else None
        ),
    }
