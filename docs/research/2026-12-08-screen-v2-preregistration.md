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

Not yet run.
