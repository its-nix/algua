# Research screen v2: preregistration

**Committed 2026-12-08, before any calibration run.** One planted-edge run was scored on 2026-12-08
while the calibration was being designed: a uniform +0.13R/trade edge on 253 train trades. It
reached train t 2.35, failed the v1 t bar (4.19) and the all-session deletion check, and passed the
active-session deletion check. No other calibration result and no real-idea result under v2 has
been looked at. Rules: [funnel spec](../superpowers/specs/2026-12-08-self-improving-futures-funnel.md)
§4 rule 4 and §5.2.

## Why v1 is replaced

- **The t bar counts every variant ever scored** (Bonferroni over 3,626, so t ≥ 4.19). It makes
  the research screen the lifetime error control, but PRD §9.2 gives that job to the blind holdout
  and forward evidence. Under v1 no edge of tradeable size can pass, so those stages never receive
  anything.
- **Deletion removes the best 5% of all sessions.** For a rule active on 8% of days, that is about
  two-thirds of its active days, which rejects sparsity rather than the dependence on a few days
  that PRD §9.6 targets.

## v2 checks (fixed now)

1. Train net dollars positive.
2. Train daily t ≥ **T\***, a fixed number chosen below. It does not rise with the trial count.
3. Beats the matched random-time control on train.
4. Neighbour plateau on train (unchanged from v1).
5. Deletion on train:
   - still profitable after removing the best ceil(5%) of **active** sessions (non-zero P&L);
   - still profitable after removing any one calendar quarter;
   - at least three of four chronological blocks positive.
6. Validation net dollars are **reported, not required.** One validation year holds about 20
   trades of a sparse rule, so requiring it costs about a third of the power. The two-year blind
   holdout is the out-of-sample test.

## How T\* is chosen (fixed now)

- **Calibration grid:** `algua futures screen-calibrate`, oracle-v1, bracket 20/20 ticks:
  - f ∈ {0.08, 0.3, 1.0};
  - q = 0.5 (pure null, a sanity check) with 30 seeds;
  - q ∈ {0.53, 0.54, 0.55, 0.56} with 150 seeds each;
  - q ∈ {0.575, 0.6, 0.625, 0.65} with 30 seeds each.
- **Boundary null:** at each f, the q cell whose mean realized train R per trade is closest to
  zero while still ≤ 0. It is the hardest zero-edge case: costs exactly cancel the gross edge.
- **T\*** is the smallest value on a 0.05 grid in [1.50, 4.50] such that, at every f, the
  boundary null's screen-v2 pass count has a one-sided 95% Clopper–Pearson upper bound ≤ 2%.
  `algua futures screen-choose-t` encodes this rule.
- **If no grid value meets this**, v2 is not adopted, and the result is recorded here.
- **Reported with T\* (never used to choose it):** the power at each power cell, and the expected
  false candidates per month, which is the boundary-null pass rate times the number of ideas scored
  in the last 30 days.

## After T\* is chosen

1. Record T\*, the null upper bounds and the power table below, and commit them.
2. Then set `screen.CURRENT = "v2"` and re-screen the ledger.
3. Candidates go to independent review and the blind holdout. T\* stays fixed until a new
   preregistration.

## Result

**Run 2026-12-09 09:20 UTC** (supervisor, `algua futures screen-choose-t` on the VPS over all
2,250 stored calibration runs). **No T\* exists, so v2 is not adopted and v1 stays current.**

| f | boundary null q | runs | mean train R/trade | v2 passes at any t | upper bound with 0 passes |
|---|---|---|---|---|---|
| 0.08 | 0.575 | 30 | −0.015 | 0 | 9.5% |
| 0.3 | 0.575 | 30 | −0.007 | 0 | 9.5% |
| 1.0 | 0.56 | 150 | −0.022 | 0 | 2.0% |

**Why no T\* exists:** the costs cancel the edge near q = 0.575 at f = 0.08 and 0.3, not inside
the 0.53–0.56 band that got 150 runs. Those two boundary cells have 30 runs each. With 30 runs,
the one-sided 95% Clopper–Pearson bound is at least 9.5% even with zero passes. That is above the
2% target for every T. The miss comes from how many runs the boundary cells have, not from the
screen passing nulls: neither boundary cell had a single v2 pass at any t.

No power table is reported, because the rule reports power only at a chosen T\*. No real idea
was screened under v2.

## Amendment 1 (committed 2026-12-09, before any new run)

**What was seen before writing this:** the Result above, plus the per-cell v2 pass counts of the
stored runs, which a read-only query printed while diagnosing the result. No real idea was looked
at under v2.

**The one change:** each cell picked as a boundary null needs at least 150 runs, the size the
original design gave its near-null cells.

**Run:**

```bash
algua futures screen-calibrate --f 0.08 --f 0.3 --q 0.575 --seeds 150
```

- It adds seeds 30–149 to the two 30-run boundary cells. Stored seeds are skipped.
- That is 240 runs, about 40 minutes on the VPS.

**Then:**
- Rerun `screen-choose-t` with the rule otherwise unchanged:
  - the same choice of boundary null, recomputed from the new means;
  - the same 0.05 grid and the same ≤ 2% upper bound.
- If a recomputed boundary cell still has fewer than 150 runs, top it up the same way first.
- Record the outcome here as Result 2, then follow "After T\* is chosen", or keep v1 if there is
  still no T\*.
- There is no further amendment of this rule without a new preregistration.

## Result 2

**Run 2026-12-09 11:25 UTC** (supervisor, `algua futures screen-choose-t` on the VPS over all
2,490 stored calibration runs, after Amendment 1's 240 top-up runs finished at 11:01 UTC).
**T\* = 2.80. Screen v2 is adopted with `V2_T_MIN = 2.8`.**

Boundary nulls at T\* (each has 150 runs, so no further top-up is needed):

| f | boundary null q | runs | mean train R/trade | v2 passes at T\* | one-sided 95% upper bound |
|---|---|---|---|---|---|
| 0.08 | 0.575 | 150 | −0.000 | 0 | 1.98% |
| 0.3 | 0.575 | 150 | −0.001 | 0 | 1.98% |
| 1.0 | 0.56 | 150 | −0.022 | 0 | 1.98% |

T\* is above the grid floor because some boundary-null runs pass every other v2 check with a train
t below 2.8; one such pass in 150 runs already puts the upper bound above 2%.

**Power at T\*** (pass rate of the whole v2 screen; reported, never used to choose T\*):

| f | q | runs | mean train R/trade | pass rate |
|---|---|---|---|---|
| 0.08 | 0.6 | 30 | +0.032 | 0% |
| 0.08 | 0.625 | 30 | +0.075 | 6.7% |
| 0.08 | 0.65 | 30 | +0.125 | 33% |
| 0.3 | 0.6 | 30 | +0.038 | 3.3% |
| 0.3 | 0.625 | 30 | +0.081 | 43% |
| 0.3 | 0.65 | 30 | +0.126 | 93% |
| 1.0 | 0.575 | 30 | +0.004 | 0% |
| 1.0 | 0.6 | 30 | +0.048 | 53% |
| 1.0 | 0.625 | 30 | +0.092 | 100% |
| 1.0 | 0.65 | 30 | +0.137 | 100% |

At about +0.10R per trade, power is roughly 100% for a rule trading every session, roughly 60% at
f = 0.3, and about 20% for a sparse rule (f = 0.08). Sparse edges stay hard to detect on
train alone.

**Expected false candidates per month:** the boundary-null pass rate at T\* is 0 of 150 at every
f, so the point estimate is 0. The upper bound is 1.98% × 676 ideas scored in the last 30 days ≈
13. The ledger's long-history table started 2026-12-07, so the scoring pace (about 200 ideas a
day) will raise that bound; the blind holdout remains the error control.

Next: `screen.CURRENT = "v2"` ships in the same PR as this result. After the deploy, every v2
candidate goes to independent review, then the blind holdout. No real idea had been screened
under v2 when this was written.
