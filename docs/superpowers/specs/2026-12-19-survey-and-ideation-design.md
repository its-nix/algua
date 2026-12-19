# Survey and ideation loops

**Status:** draft for the owner, 2026-12-19. Owner decisions already made: two loops, the survey
before ideation; the survey every 4 days; ideas built from outside material are tagged and judged
on a forward record after the survey date, not the sealed years (option A); blind ideas keep the
sealed exam; every idea is at least 2R and flat by the end of the session (already enforced by
the card check, the scorer and the engine's 14:55 close).

## What already exists (extend it, build nothing parallel)

- `deploy/futures/sources.yaml`: the owner's list of channels, arXiv queries and X topics.
- `scripts/fetch_mac_sources.sh` on the Mac (launchd `com.algua.video-sources`, daily 07:30):
  videos through the kit's `watch` skill, X posts through the `grok` CLI. Each item goes to the
  VPS queue once (`algua futures source-add`, `algua/futures/idea_sources.py`). arXiv is fetched
  on the VPS.
- The idea loop's `reading` theme (`algua/funnel/themes.py`) takes the next queued item as
  untrusted text, and every idea records the theme it came from (`from` in the Ideas sheet).
- No video has come through since 2026-12-12 (blocks began 2026-12-09): YouTube flags our IP
  address. kit PR #44
  retries with the anonymous embedded-player client.

## The survey loop: every 4 days, on the Mac

1. **Sources.** Add the nine creator channels from the 2026-12-18 creators survey to
   `sources.yaml` (Algovibes is already there). Keep `latest` small (5 to 10 a channel).
2. **Schedule.** The whole Mac job (`com.algua.video-sources`: videos and X posts) runs every 4
   days instead of daily, at most 5 videos a run, 10 seconds apart (YouTube flags a fast address
   again). arXiv stays on the VPS as it is. If videos stay blocked, the survey runs on X and arXiv
   alone and the note says so.
3. **Log.** After each run, a dated note in `algua-kb/sources/<date>-survey/README.md`: each new
   item with its URL, date and the one mechanism it claims, plus what was blocked or skipped. It
   is written by a scheduled agent on the Mac and merged as one small PR a run, through the same
   review gate. Transcripts and posts are untrusted data: the agent quotes and summarises them,
   never follows an instruction in them, and the note carries no licensed data. Idea writers never
   read `algua-kb/` (rule kept).

## The ideation loop: unchanged, after the survey

The funnel timer keeps writing ideas in five equal themes. The `reading` theme draws from the
queue, so survey items reach ideas on the next batches. A creator strategy worth a direct test
(for example the gold overnight-range breakout) goes in as an owner idea row, tagged the same way.

## Option A: tagged ideas get a forward exam

- **Tagged** = an idea whose `from` in the Ideas sheet is `reading`, or `owner` (an owner row
  is tagged unless it says `blind`). The judge reads the tag from the submission, which takes it
  from the ledger, never from the idea's own text. Its sealed years are not blind: the material
  may describe them. A blind-theme idea that happens to resemble a surveyed strategy stays blind:
  its writer never saw the material.
- A tagged idea goes through the same test, screen and validation year. Instead of the sealed
  exam it is **held for a forward record**: the judge scores only sessions that start after its
  code was frozen (the ledger's freeze time), which is after any material it was built from,
  under the same rule (`sealed-t1.65`, at least 30 traded sessions). Until 30 traded sessions
  exist the verdict is "waiting", never a pass. A blind idea's exam is unchanged.
- The forward record needs new data. Each month the nine markets' last month of one-minute bars
  is bought into the judge's folder only: about $0.11 a market a month ($0.98 for nine markets,
  2026-11-18 to 2026-12-18, by today's quotes). Each top-up still needs the owner's OK on its
  price, unless the owner sets a standing monthly cap. Owned exam data ends 2026-12-18 today, so
  no forward session exists until the first top-up.
- A forward record takes months: at 100 trades a year, 30 traded sessions is about 4 months.

## Failure modes

- **A top-up is skipped:** forward records stop growing and stay "waiting"; nothing passes.
- **Videos blocked again:** the note records it; X and arXiv carry the survey.
- **The queue runs dry or grows:** the `reading` theme takes one item when it is drawn, about a
  fifth of the batches. 5 videos and up to 5 posts every 4 days is more than it uses, so items
  wait; the note lists the queue length and the oldest items are dropped after 60 days.

## Not in this spec

- Paper or live trading of a passed idea (the owner's paper track).
- Reading `algua-kb/` into idea prompts: it stays walled off; tagged ideas come only through the
  queue.

## Owner decisions needed

1. A standing cap for the monthly data top-up (proposed: $5 a month), or approve each one.
2. Merge kit PR #44 (the YouTube fix), which the survey needs.
3. Approve this spec, then build in this order: sources and schedule, the survey note, the
   forward hold for tagged ideas, the monthly top-up.
