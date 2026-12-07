---
name: interpret-results
description: How to read algua backtest, walk-forward, sweep, and gate JSON — what the metrics mean, what "good" looks like, the promotion-gate criteria, and the overfitting/look-ahead pitfalls to watch. Use when judging results and deciding promote vs discard.
---

# Interpreting algua results

This playbook belongs to the frozen stock lane. For futures research inputs and the one-way
mailbox, use PRD §§6 and 13. Stock outcomes stay outside futures research (§20).

Every command emits JSON on stdout. Judge a strategy on **out-of-sample** evidence, not the
in-sample backtest. Be skeptical: a great single backtest is the easiest thing to produce by
accident.

## What the outputs contain

- **`backtest run`** → `metrics`: `sharpe`, `total_return`, `max_drawdown`, plus `config_hash`,
  `snapshot_id`, data provenance. This is **in-sample** — necessary, not sufficient.
- **`backtest walk-forward`** → `window_metrics` (per out-of-sample window) and `stability`
  (`pct_positive_windows` = fraction of the K windows with positive return; `min_sharpe` = the worst
  window's Sharpe). The **holdout is WITHHELD here** — `research promote` is the only command that
  reveals it (and burns it, single-use). Stability tells you whether performance is consistent or
  driven by one lucky window; the burned holdout (seen at promote time) is the headline evidence.
- **`backtest sweep`** → ranked combos by `mean_sharpe` or `min_sharpe`. Useful for exploration,
  but see "search breadth" below.

## The promotion gate (what `research promote` checks)

The gate is an **integrity floor** (factory soft gate, market-first selection — see
`docs/superpowers/specs/2026-08-10-strategy-factory-design.md`). It passes iff the BINDING
checks hold (those without `"advisory": true` in `checks`):
- `pit_required` — PIT universe coverage
- `min_holdout_observations >= 63` (the power floor)
- `holdout_sharpe_floor > 0.0` — the RAW holdout Sharpe (a losing book never passes)

Everything statistical is computed and recorded as **advisory** (`"advisory": true` on the
check; it never vetoes): `holdout_sharpe >= 0.5`, `holdout_return > 0`, and the one trial-aware
quality signal, `dsr_evidence`/`dsr_bootstrap` (deflated Sharpe; its trial count `dsr_n_trials` is
max(your strategy's lifetime sweep combos, every strategy's sweep combos in the last 90 days)).
READ the failed advisory flags anyway — DSR is the best quality evidence you have for your
promote/discard judgement, and the recorded holdout Sharpe sets the
FORWARD gate's bar (realized Sharpe >= 0.5×holdout): an overfit-inflated holdout self-punishes
in paper. The forward gate, not this one, is the harsh threshold.
**Never relax the floor to force a pass.** A floor fail means discard (or a better hypothesis).

## What "good" looks like

- Holdout Sharpe comfortably above the threshold, not scraping it.
- Most windows positive AND the worst window not deeply negative (consistency, not one big win).
- Holdout performance in the same ballpark as in-sample (a large in-sample/holdout gap is an
  overfitting smell).

## Pitfalls to watch

- **Search breadth / overfitting.** The more parameter combos you sweep, the more likely one looks
  good by chance. The gate counts every combo you searched from the recorded `backtest sweep`
  trials (breadth is measured, never declared) and feeds it to the DSR as its trial count; a failed
  `dsr_evidence` after a wide search is the signal that the holdout Sharpe may be selection luck.
  The holdout is your defense against search-induced overfitting.
- **Look-ahead.** The engine enforces the `t→t+1` execution lag, which does not detect leakage
  inside a feature or signal. Re-read `signal`/`signal_panel`, or `score(context)` for context
  strategies, for future-data access and full-sample fitting. Fast/canonical parity proves
  agreement, not scientific validity.
- **Tiny samples / degenerate periods.** Very short windows or flat data produce noisy metrics;
  prefer a multi-year `--start/--end`.
- **The judgment layer.** `algua-kb/principles/research-methodology.md` explains *why* these walls exist,
  the leakage vectors no wall catches, and how to read an in-sample↔holdout gap honestly.
- **Overlays show up as time-varying gross exposure.** A strategy with a `regime_gate` overlay sits
  partly in cash through stressed regimes, so `avg_gross_exposure` < 1 and Sharpe is earned on less
  capital at risk; a `trailing_stop` shows as extra turnover around drawdowns. Compare against the
  same signal WITHOUT overlays before crediting the overlay — the gate does not treat overlaid
  strategies differently.

## Your recommendation

When delegated a results set, return a clear **promote** or **discard** with one or two sentences
of reasoning grounded in the holdout + stability numbers and the gate decision. You do not run
state-changing commands or author code — you judge.
