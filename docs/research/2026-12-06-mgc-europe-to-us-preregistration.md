# Preregistration: gold European-session move continues into the US day (MGC)

Registered 2026-12-06, before any gold data was bought or viewed. Owner-approved research-only
exception to PRD §8 (a second, economically different market before MES version 1 finishes).
Execution stays MES-only; nothing here changes gates, capital or permissions.

## Why this test

Ten MES cash-session ideas (~79 variants) found no edge after costs (roadmap H4). An independent
review (2026-12-06) advised against more MES rules of the same kind and suggested instead one test that
differs in **market** (gold is driven by the dollar and real rates, not equity flows) and in
**trade type** (one entry per day, held for hours, closed by the deadline, paying the spread once).
If this test fails, paid discovery pauses until the PRD §19 review; the paper desk continues.

**Hypothesis.** Gold's direction during the European morning carries into the US session: news
priced in London is absorbed gradually as US participants arrive. Long or short MGC at 07:00 CT in
the direction of the 02:00→07:00 CT move, if that move is large relative to recent days.

## Data (bought only after this file is committed)

- Databento GLBX.MDP3 OHLCV-1m, **GC by volume rank (`GC.v.0`)**, which gives actual-contract prices.
  The price path uses full-size gold because its minute trades are denser and closer to MGC's real fill
  conditions. P&L is booked at MGC size, $1 per $0.10 tick.
- Window 2010-06-06 → 2026-11-27. Train 2010-06-07 → 2023-11-26, validation → 2024-11-26, sealed
  2024-11-26 → 2026-11-26. The sealed window is stored and **never read** (`read_bars(end=cutoff)`).
- MGC BBO-1m for October 2024 (validation) only, for the spread check below.
- Private, as with MES: kept outside the repo, with no raw rows in output.

## Rule (one idea; 9 variants)

- Trade date D, all times in Chicago time. A day is used only if it has
  - a 02:00 bar and a 07:00 bar on the same contract;
  - at least 450 of the 480 minutes from 07:00 to 15:00;
  - a normal 15:00 deadline. Early closes and short days are skipped and counted.
- `E` = close(07:00 bar) − close(02:00 bar), in ticks. `s` = mean |E| over the prior `lookback`
  (20) used days.
- If |E| ≥ `k_pct` (100)% × s: a limit entry at the 07:00 close, side sign(E), stop `stop` (50) ticks
  ($50, the top of the PRD $20–50 band), target `target` (150) ticks. The entry expires at 14:45.
  Exit at 14:55 if still open. One trade per day.
- Variants: the base plus 80%/120% of each of the four parameters = 9. No other tuning.

## Costs

- $1.00 per side for MGC fees (IBKR all-in, rounded up).
- Base costs follow H3: a limit fills only when price trades through it, 1 tick slippage on stops and
  the timed exit, and the worse outcome when one bar touches both stop and target.
- **Stressed** costs add 1 more tick on every fill. The **stressed result is the one that counts.**

## Checks before scoring

If either check fails, the test stops as "does not fit" and nothing is scored.

1. **Risk band.** On validation, the 50-tick stop is at least 25% of the median 07:00–14:55 range. If
   it is narrower, a $50 one-MGC stop is noise against gold's current volatility, and widening the
   band is an owner decision.
2. **Spread.** The median MGC spread from 07:00 to 14:55 in October 2024 is at most 2 ticks.

## Pass criteria

All must hold to become a holdout candidate:

1. Train net profit is greater than 0 at stressed costs. The session-level t is at least 2.
2. The rule beats the matched random control: same bracket, entry minute and side on a seeded peer day.
3. Plateau: at least 80% of the 8 neighbours are positive, and their median is at least 50% of the base.
4. Train passes the deletion-robustness check.
5. Validation net at stressed costs is at least 0. Validation is used only as confirmation, never
   for tuning.

A pass earns a blind holdout submission (§9.2) and paper observation only. A fail ends this idea:
no rescue variants.

## Amendment 1 (2026-12-06, before any scoring)

The first run stopped at the risk-band check. On validation the median 07:00–14:55 CT range was
231 ticks, so a 50-tick stop was under 25% of it. The spread check passed with a 2-tick median.
That fit check is the only result seen; no profit or loss of any variant has been computed.

The owner approved a **$100 per-trade risk band for this research only**. It does not change paper or
live limits, the $600 pilot or the $1,500 halt.

- Changed: `stop` is now 100 ticks ($100, about 43% of the median range) and `target` is now 300
  ticks, keeping 1:3.
- Unchanged: everything else, including the neighbours (80%/120% of each parameter, 9 variants), costs,
  the checks and the pass criteria.

This is the only amendment. If the test fails, it ends the idea, with no rescue variants, and paid
discovery pauses until the PRD §19 review.
