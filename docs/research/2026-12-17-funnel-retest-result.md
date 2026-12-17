# The 40 ideas stopped by a guess: tested, and no edge

Question and decision rule, [fixed before the run](2026-12-17-funnel-retest-preregistration.md): do the ideas, as first
written, beat zero on average before costs on 2019 to 2023?

**Answer: no.** The 32 ideas that could be tested averaged +0.6 R before costs over those five years (t 0.29; 1.65 was
needed), and -0.6 R without the best one, which is the rule's second condition. None of the 40 passed the funnel. By the rule, no more batches of this kind
are run, and the next proposal to the owner is ideas held for several days.

The first two tables are what the preregistration asked for, and so is the comparison of guess, measured gain and 3 times the cost. Everything marked "afterwards" was looked at
later and decides nothing.

Run: `algua funnel reopen`, then `algua funnel work --cards 50` on the server, 2026-12-17, code at `9025b34d` (this
document changes no code), research panel (2010-06 to 2023-11). No crash; one pause of about two hours at the critic model's usage limit.

## Where the 40 ended

| Step | Ideas | Why |
|---|---|---|
| 3. The attack | 8 | five need data we do not hold, two contradict themselves, one repeats an earlier idea |
| 4. First test, 2010 to 2018 | 30 | 27 under the t of 1.00 before costs that is needed. 17 traded on fewer than 20 days a year, the least allowed; for three of them that was the only failure |
| 6. Screen | 2 | net t under 2.70: `crude_inventory_hedge_followthrough`, `wednesday_euro_rollover_fade` |
| Passed | 0 | |

Step 5, refining, allows zero fixes, so nothing ends there.

## The average, 2019 to 2023, before costs

| Ideas | R per idea over five years | t |
|---|---|---|
| **32 new ideas (the preregistered number)** | **+0.6** | **0.29** |
| without the best, `crude_inventory_hedge_followthrough` | -0.6 | -0.29 |
| all 41 tested, with the nine of batch 1 | -0.2 | -0.13 |
| afterwards: without the worst, `month_end_duration_concession` | +1.7 | 0.84 |

Afterwards: the 32 ideas made 3,675 trades and paid 325 R in costs, 10.2 R each. The result
before costs is uncertain by about 4 R per idea either way (two standard errors), so even the friendly end, about +4.5 R,
covers less than half of the costs. Batch 1, with nine ideas, could not tell (-3.1 R, t -0.87).

## Was the writer's guess any good?

Gain per trade before costs for new ideas with at least 40 trades in the period (a cut chosen
afterwards: with fewer trades the measured gain is mostly noise; the row for one round trip was added afterwards too). Guess, gain and cost
are all in percent of the market's average daily range over the last 20 sessions; one round trip costs 1.2 to 3.3%, by market:

| | 2010 to 2018 | 2019 to 2023 |
|---|---|---|
| Ideas | 23 | 20 |
| Median guess | 3.0 | 3.0 |
| Median measured | -1.2 | +0.1 |
| Measured at or above the guess | 2 | 3 |
| Measured at or above one round trip's cost | 4 | 4 |
| Measured at or above 3 times the cost | 0 | 1 |

Afterwards: for these ideas the guesses were mostly too high, not too low. None of the 40 cleared the funnel. The one measured above 3 times its cost, `sequential_risk_liquidation`, lost before costs in 2010 to 2018. Three failed
the first test only by trading too rarely, so the screen never saw them; that is not evidence against them, nor for them.

## The 32 ideas

t and trades are before costs; the last two columns are R over 2019 to 2023.

| Idea | Market | 2010-2018: t, trades | 2019-2023: t, trades | before costs | after costs |
|---|---|---|---|---|---|
| `wednesday_euro_rollover_fade` | 6E | 2.85, 422 | -0.2, 249 | -4.2 | -36.5 |
| `gold_led_equity_hedging` | SP | 1.46, 3 | 1.37, 2 | +0.5 | +0.4 |
| `gold_concealed_accumulation` | GC | 1.34, 129 | 0.93, 84 | +9.5 | +6.6 |
| `gas_overnight_hedge_followthrough` | NG | 1.14, 167 | 1.68, 120 | +25.6 | +18.7 |
| `crude_inventory_hedge_followthrough` | CL | 1.07, 419 | 1.85, 248 | +36.2 | +26.8 |
| `industrial_hedge_catchdown` | SP | 1.0, 1 | -0.04, 3 | -0.1 | -0.2 |
| `tokyo_importer_payment_flow` | 6J | 0.91, 522 | 0.71, 293 | +10.2 | -89.3 |
| `gold_benchmark_pressure_fade` | GC | 0.7, 309 | -0.86, 190 | -13.3 | -19.6 |
| `gold_defensive_niche` | GC | 0.61, 14 | 1.02, 9 | +4.0 | +3.7 |
| `treasury_activity_equity_hedging` | SP | 0.19, 459 | -0.63, 293 | -7.8 | -20.8 |
| `copper_supply_rejection` | HG | 0.18, 13 | -1.06, 9 | -3.7 | -4.3 |
| `energy_basket_equalization` | CL | 0.0, 2 | no trade | +0.0 | +0.0 |
| `copper_band_hysteresis` | HG | -0.48, 411 | -0.52, 307 | -11.5 | -29.6 |
| `copper_month_end_hedging` | HG | -0.53, 272 | -0.36, 163 | -5.8 | -14.5 |
| `oil_led_equity_chasing` | SP | -0.57, 128 | 0.77, 199 | +7.3 | -1.8 |
| `gas_procurement_recurrence` | NG | -0.58, 291 | -1.35, 185 | -23.8 | -34.8 |
| `sequential_risk_liquidation` | SP | -0.68, 69 | 2.07, 41 | +19.3 | +18.3 |
| `bond_collateral_release` | ZN | -0.76, 60 | -2.25, 32 | -12.1 | -17.0 |
| `friday_gas_nomination_continuation` | NG | -0.77, 202 | -0.83, 141 | -10.4 | -19.9 |
| `tokyo_fix_exhaustion` | 6J | -0.87, 30 | 0.21, 22 | +0.9 | -3.8 |
| `dollar_duration_misread_reversal` | ZN | -1.0, 1 | -1.41, 2 | -2.0 | -3.1 |
| `european_copper_hedge_chase` | HG | -1.01, 190 | 1.03, 137 | +11.1 | +1.1 |
| `coupled_currency_release` | 6E | -1.04, 61 | 0.77, 28 | +4.6 | +1.0 |
| `isolated_european_hedge_fade` | SP | -1.41, 71 | 0.68, 28 | +3.3 | +2.4 |
| `weekend_gas_hedge_continuation` | NG | -1.43, 85 | -0.29, 47 | -2.5 | -5.3 |
| `midmonth_tax_liquidation` | ZN | -1.5, 209 | 0.37, 123 | +5.5 | -10.5 |
| `mortgage_duration_shedding` | ZN | -1.54, 21 | 1.37, 24 | +9.3 | +5.0 |
| `pre_inventory_producer_hedging` | CL | -1.6, 220 | 0.23, 138 | +2.9 | -2.4 |
| `crude_report_insurance_fade` | CL | -2.07, 216 | -0.09, 135 | -1.1 | -6.8 |
| `oil_led_gold_rebalancing` | GC | -2.08, 413 | 0.34, 238 | +4.0 | -7.0 |
| `month_end_duration_concession` | ZN | -3.26, 277 | -3.6, 156 | -35.6 | -59.5 |
| `oil_consumer_hedge_chasing` | CL | none, 1 | -0.66, 29 | -2.1 | -3.8 |

The best idea of 2010 to 2018, `wednesday_euro_rollover_fade` (t 2.85), made nothing in the next five years (t -0.20).
That is what the best of many ideas without an edge would look like.

## What we learned (afterwards)

1. **Within one session, costs decide.** An average idea here needs about 10 R in five years to pay its costs; before costs
   it made 0.6 R, which cannot be told from zero.
2. **A good story is not evidence.** The writer gave each idea a cause and somebody who pays. As a group they did no
   better than zero.
3. **Cards still misjudge how often they trade.** Nine of the 32 made fewer than 40 trades in 2010 to 2018, and 17 traded on fewer
   than 20 days a year; the writer had claimed 20 or more for nearly all of them.

## Limits

- It speaks about this writer, these eight markets and trades closed within a session; not about other holding
  periods, and not about every possible idea.
- An average can hide a single real edge. Each idea also had its own test, and none passed it.
- Ideas were not refined (zero fixes, the rule since the [fake-idea test](2026-12-16-funnel-fake-ideas-result.md)).

The 32 settings are in the trial ledger (`funnel`, snapshot of 2026-12-17: 41 with the nine before). The look at 2019 to
2023 happened once, after the last idea had ended, with the frozen code; it chose nothing.
