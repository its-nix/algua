# Futures candidates and their review

A candidate passed research screen v3. It is not an edge: the screen lets about 0.7% of worthless ideas
through. Each one is reviewed here, then sent once to the blind final exam. Exam results never appear here.

## 2026-12-11: the old ideas, re-scored once
All 857 scored ideas from before screen v3 were re-scored in equal risk, with costs at one index level,
on the VPS (00:01–03:09 UTC, scorer `vol-search-v2`, T\* = 2.70).

| | Result |
|---|---|
| Ideas passing the screen | **6 of 857** |
| Passes expected if every idea were worthless | about 6 |
| Median train t of each idea's best setting | −0.02 |
| Best train t | 3.46 |
| Could not be scored | 3 |

**Reading:** as a group, these ideas look no better than chance. Fixing the measurement did not reveal a
hidden pool of good ones. The six may include a real edge, but their number is no evidence of it.

**Errors:** `five_minute_or_high_break_close` and `five_minute_or_low_break_buy` use an 8,000-tick stop,
larger than the index itself in early years. `overnight_skew_regime_switch` has a bug. All three also failed
to score before.

### The six
R is the result over the trade's own planned stop. Research R is not money an account would have made.

| Idea | Kept setting (changed from the base) | Train t | R per trade | Train trades | Validation R |
|---|---|---|---|---|---|
| `opening_disjoint_auction_chain` | stop 40 → 60 | 3.46 | 0.20 | 388 | −9.6 |
| `cash_directional_response_branching` | target 96 → 64 | 3.26 | 0.23 | 219 | +2.5 |
| `trend_day_open_stop_break` | body 48 → 72 | 2.85 | 0.50 | 59 | −6.3 |
| `displacement_clock_continuation` | stop 52 → 35 | 2.73 | 0.15 | 829 | +7.8 |
| `europe_execution_recess_restart` | stop 48 → 72 | 2.73 | 0.33 | 79 | +3.0 |
| `hour_occupies_outside_range` | max_inside 30 → 20 | 2.72 | 0.33 | 100 | +1.8 |

### Review (Claude; the ideas came from the worker's models)
- **Look-ahead:** none found. Each rule reads only bars up to its decision minute, earlier sessions and the
  finished overnight session.
- **Independent check:** the signals, fills, sizing, costs and t were rewritten from scratch, sharing only
  the data loaders. All six match the ledger on every train session, and on trades, t and validation R.
- **Concerns:**
  - `displacement_clock_continuation` loses money in train without its best 5% of days (−23.2 R).
  - `trend_day_open_stop_break` and `opening_disjoint_auction_chain` lost money in validation.
  - Several rules have entry thresholds in fixed ticks, so they trade mostly in later, higher-priced years.
  - `trend_day_open_stop_break`, `europe_execution_recess_restart` and `hour_occupies_outside_range` trade
    4 to 8 times a year in train. They may not reach the exam's 30-trade minimum.
- **Decision:** all six go to the final exam. None is excluded for a concern above, because choosing by
  judgement after seeing results would add selection the calibration does not cover.
