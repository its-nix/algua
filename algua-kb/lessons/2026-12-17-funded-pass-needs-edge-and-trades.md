---
type: learning
validity: provisional
owner: venture-lead
created: "2026-12-18"
updated: "2026-12-18"
sources:
  - "../sources/2026-12-17-what-works/logs/check-funded.md"
---
# Passing a funded account depends on the edge per trade; the number of trades sets how fast

**PROVISIONAL.** Our own arithmetic from 2026-12-17, not a test on prices.

## Lesson

At a fixed risk per trade and win shape, the profit per trade after costs sets the final chance of passing;
the number of trades mainly sets how fast. Risk size moves the chance too, and a funded bot needs a cap on
open risk plus the day's closed losses below the daily loss limit. A pass is not proof of an edge.

## Evidence

With 2R wins, 0.5% risk per trade and 150 trades a year, the chance of passing both FTMO phases is about
1 in 3 at 0 R per trade, about 59% at +0.05 R and about 79% at +0.10 R. When losses cluster, +0.10 R
drops to about 56%. It takes about a year and a half on average: at +0.10 R, passing both phases inside
one year happens only about 28% of the time (24% under the new limits). Showing a true +0.10 R with ordinary
confidence takes about 840 trades, while passing takes about 220, so a pass is not proof.

At +0.10 R and 150 trades a year the chance is about 79% at 0.5% risk and 58% at 1% under the old rules,
and 35% at 1% under the stricter new limits. The check suggests +0.15 R to +0.20 R if a pass should come
within about a year (a suggestion, not an agreed bar).

## Limits

All figures are output of an agent's simulation whose script and raw output are not published (the result tables are in the log), so they cannot be
reproduced from the repository; the clustered case uses assumed, not measured, streaks. Uses the FTMO 2-Step
Swing rules as read on 2026-12-17 (10% and 5% targets, 5% daily and 10% total loss). Stricter limits (3%
daily loss) apply from that day to "selected countries" shown only at checkout; the list is not public and
our country is unchecked. Where they apply, they barely matter at 0.25% to 0.5% risk, but at 1% risk and 300
trades a year the pass rate falls from 57% to 20%, unless the bot stops opening trades that could breach 3%
if every stop is hit.
