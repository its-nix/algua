# Volatility-sized measurement for the futures funnel

**Status: design approved by the owner 2026-12-10.** It replaces how ideas are sized, tuned, screened
and examined. It extends the [funnel spec](2026-12-08-self-improving-futures-funnel.md) (§5.2, §5.6)
and changes no live, capital or broker authority. The idea worker stays paused until slice 4 ships.

## Why

- **Fixed stops make one rule a different trade each year.** 957 of 970 ideas use stops in fixed
  ticks. A 40-tick stop was most of a median day's range in 2012–13 and a sixth of one in 2021–22.
- **Dollar P&L weighs years by volatility.** The t-stat is dominated by the volatile years.
- **Calibration covered one payoff.** The planted edges used a 20/20-tick bracket, never a trend
  payoff, and the 150-run cells could only accept a bar with zero passes. That inflates the bar.
- **The final exam was underpowered.** A 5% test on two sealed years passes only about 4 in 10
  strategies with a true yearly Sharpe of 1 (normal approximation).

## Design

### 1. Size
- **ADR** is the mean high–low range, in ticks, of the 20 sessions before the trade. No trade is taken
  with fewer than 20.
- Stops, targets, trails and break-even distances are shares of ADR.
- **R** is the dollars lost at the planned stop. Every trade risks the same R, so each result is its
  net dollars (after simulator fees and slippage, restated for research at
  one index level: [amendment 1](../../research/2026-12-10-screen-v3-preregistration.md)) divided by its own stop's dollars. Contract counts
  are fractional in research. Whole-contract rounding is a deployment check.
- Every statistic below uses the daily sum of R, zero days included.

### 2. Settings
- Each idea is scored at its base parameters and at 2/3 and 3/2 of each of its first four parameters,
  one at a time: at most nine settings.
- The setting with the highest train t is kept, if it has at least 40 train trades.
- A setting that raises an error counts as one that lost money.

### 3. Screen v3 (train only)
1. The kept setting's train t is at least **T\***, calibrated on this whole procedure.
2. At least two-thirds of the other settings make money.
3. It beats the matched random-entry control.
4. No single quarter carries the profit, and at least 3 of 4 chronological blocks make money.
5. It makes money in both the calmer and the more volatile half of train sessions (split at the
   median ADR), unless the idea declared its regime before it was scored.

**Reported, never required:** the result without the best 5% of active days, and validation.

T\* allows at most 2% of zero-edge ideas through. Rule and cells:
[preregistration](../../research/2026-12-10-screen-v3-preregistration.md).

### 4. Final exam (judge v2)
A reviewed candidate is judged once, at its kept setting, on the sealed window:
- net R on sealed sessions is positive; **and**
- the t of daily R over train, validation and sealed sessions together is at least 3.

The submission carries the research side as three numbers (sessions, sum and sum of squares of daily
R). The judge adds the sealed sessions and publishes only pass, fail or inconclusive. Research still
never sees sealed data or results.

Below 30 sealed trades the verdict is *inconclusive* (owner-confirmed 2026-12-10; the old minimum was
100). A rule trading on 1 day in 10 makes about 50 in two years, so it could never have passed, and the
15-year t now carries most of the evidence.

### 5. Old ideas
All scored ideas are re-scored once after T\* is committed. Most use fixed ticks, so one formula
converts them: `share of ADR = ticks / 160`. 160 is the typical range the worker's brief quoted when
they were written, so it uses no result. It applies, field by field, only where the base setting
always emits the same distance. Distances the rule already scales are left alone. The floor is 8 ticks.

**Known limit:** entry conditions written in ticks (a 16-tick gap, say) are not converted.

Expected from about 850 worthless ideas, by the adopted calibration: roughly 6 past the screen and 1
past the exam. Review and
paper trading come after both.

### 6. First new test
Our version of the Algovibes viewer strategy on S&P and Nasdaq, preregistered separately. 2010–2019
is the clean period. 2020 onwards, including the sealed years, is not blind for it: its results were
published.

## Slices
- [x] 1. This spec and the preregistration.
- [x] 2. ADR sizing, R results, the settings grid and the v3 checks, with tests.
- [x] 3. The outcome bank and calibration; commit T\* and its power table.
- [x] 4a. Adopt screen v3 and judge v2, update the worker's contract.
- [x] 4b. Re-score the old ideas once, record the result, resume the worker. 6 of 857 passed, about what
  luck gives: [review](../../research/futures-candidates.md).
- [ ] 5. Nasdaq loader and the viewer-strategy test.

## Not in scope
Prop-account sizing, desk contract counts and paper execution. Those follow a strategy that passes.
Ideation, including which markets to research, is the next design.
