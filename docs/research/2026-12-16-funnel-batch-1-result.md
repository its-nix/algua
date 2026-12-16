# The one funnel's first batch: 50 ideas, no edge shown

Question, set before the batch ([spec](../superpowers/specs/2026-12-15-one-funnel-design.md), "First batch"): do the
ideas, as first written, beat zero on average before costs on 2019 to 2023? If not, the approach changes instead of
more batches being run.

**Answer: no evidence that they do.** The tested ideas averaged -3.1 R before costs over those five years, which
cannot be told from zero (t -0.87; 1 R is the risk of one trade). One crude oil idea made all of that loss; the other eight
together were slightly positive (+3.0 R). This is not proof that the writer has no skill: only 9 of the 50 ideas were tested. The
other 41 stopped before any price was read, 40 of them on the writer's own estimate of their size.

Run: `algua funnel work --cards 50` on the server, 2026-12-16, code at `c48b298b`, research panel
(2010-06 to 2023-11). No crash, no pause.

## Where the 50 ended

| Step | Ideas | Why |
|---|---|---|
| 2. The case | 40 | the writer's own expected gain is under 3 times the cost (4 of them also trade under 20 days a year) |
| 3. The attack | 1 | needs data we do not hold |
| 4. First test, 2010 to 2018 | 7 | t before costs under the 1.00 that is needed; five of them also did no better than random timing, four traded too rarely |
| 6. Screen | 2 | net t 1.66 and -0.22, where 2.70 is needed |
| Passed | 0 | |

## The nine tested ideas, before costs

| Idea | Market | 2010-2018: t, trades | 2019-2023: t, trades |
|---|---|---|---|
| `quiet_gold_premium_fade` | GC | 2.04, 170 | 0.81, 101 |
| `nearby_crude_roll_pressure` | CL | 1.82, 503 | -1.60, 290 |
| `asian_gold_protection_unwind` | GC | 0.36, 228 | -0.63, 137 |
| `carry_appetite_gold_unwind` | GC | 0.06, 8 | -0.73, 6 |
| `gold_follows_duration_bid` | GC | 0.05, 217 | 0.07, 66 |
| `copper_risk_grid_lag` | HG | -0.70, 402 | 0.16, 260 |
| `crude_settlement_pressure_reversal` | CL | -1.17, 5 | -0.20, 6 |
| `crude_reservoir_overflow` | CL | -1.61, 37 | -0.84, 23 |
| `defensive_repricing_gold_followthrough` | GC | no trade | no trade |

The 2019 to 2023 column was computed once, after the batch, for this question only: the frozen code from the ledger,
scored in the same jail with the same scorer. It decides nothing about any single idea, and no writer sees it.

The average, so that it can be recomputed: for each session, the nine results before costs in R are added and divided by nine; a
session without a trade, and the idea that never traded, count as zero. Over the sessions from 2019-01-02 to 2023-11-22 these daily
averages add up to -3.1 R (the nine together: -27.8 R, of which `nearby_crude_roll_pressure` -30.8 R), and t is their mean
over its standard error. It is not the mean of the t values above.

## What we learned

1. **A guess decided most of the batch.** The size rule (3 times the cost) was judged on the writer's own estimate. The
   median estimate was 2.1 times the cost: 18 ideas between 2 and 3 times, 22 under 2, 10 at 3 or more. Nobody has shown
   that these estimates are any good.
2. **The writer expects small moves within one session.** It knew the rule and still gave 40 of 50 ideas a size below
   it. That is its own unproven estimate, as above. The [link search](2026-12-16-funnel-links-result.md) points
   the same way: links stronger than luck gives, mostly worth no more than a few times their cost.
3. **The stated frequency was often wrong.** Each of the nine cards claimed 25 or more trading days a year. Four of them
   made 0 to 37 trades in over eight years.

## Limits

- One idea decides the sign of the average: `nearby_crude_roll_pressure` made -30.8 R of the -27.8 R.
- Nine ideas, eight of them in gold or crude, are too few to say that the writer has no skill.
- Three of the nine barely traded, so they add almost nothing to the average.
- Four of the nine came from the link search, which chose its links on 2010 to 2018. Their column for those years is
  therefore flattered; the 2019 to 2023 column is not.

The nine settings are in the trial ledger (`funnel`, snapshot of 2026-12-16), counted once: the look at 2019 to 2023
scored the same nine and chose nothing. The 8,400 links compared are their own row there. The batch is stopped; what changes next is the
owner's decision.
