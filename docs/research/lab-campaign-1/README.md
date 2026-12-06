# Lab campaign 1 (2026-12-06)

Five parallel areas: `etfx` cross-asset premia (Claude), `cal` calendar and event effects (Codex), `macro` macro and volatility timing (Claude), `cry` crypto perpetuals (Codex), `rv` relative value and mean reversion (Claude). Each area writes `<prefix>.md` here.

**Outcome:** 55 distinct hypotheses and 230 counted trials across 14 families and 3 datasets.

- 0 survivors after a final re-score under the corrected lab.
- The closest results by train alpha t:

  | Hypothesis | Train Sharpe | Train alpha t | Validation Sharpe | What failed |
  |---|---|---|---|---|
  | `cry_funding_carry` | 1.78 | 2.75 | 1.18 | placebo p 0.059; DSR 0.59 |
  | `rv_month_end_rebalance` | 0.47 | 2.43 | 1.80 | DSR 0.38 |
  | `cal_halloween` | 0.69 | 2.25 | 1.52 | DSR 0.79 |
  | `rv_rsi2_index` | 0.54 | 2.08 | 1.07 | DSR 0.52 |

- Lessons and next priorities are in `../lab-loop.md`.

## Common brief given to every child agent

> You are one of five parallel research agents in Algua's first broad lab campaign. Algua is a small personal quant-trading project whose goal is real, sustainable net trading profit. Your job is to write and score ~10 GENUINELY DISTINCT strategy hypotheses in your assigned area. Do the work yourself; do not start subagents.
> 
> Worktree: /Users/liornisimov/Projects/algua-futures-20261126 (branch roadmap/futures-20261126). Read docs/research/lab.md FIRST — it is the binding contract (file format, data, evaluation, honesty rules, exact docker command). Look at algua/lab/hypotheses/etf_tsmom_12m.py as the example, and skim algua/lab/data.py + algua/lab/evaluate.py so you know exactly what the panel contains and how scoring works.
> 
> Already tested elsewhere (do not duplicate): MES intraday continuation, opening-range breakout, gap fade, late-day momentum, VWAP reversion, NR7, noise-band momentum, MES overnight drift/trend/reversal, gold Europe->US continuation, and the seed etf_tsmom_12m (12-month time-series momentum, rejected: train Sharpe 0.32, alpha t 1.96, placebo p 0.21).
> 
> Rules:
> - Write each hypothesis ONLY as a new file algua/lab/hypotheses/<prefix>_<name>.py using your assigned prefix. Do not edit any other code file. If you believe the lab itself has a bug, stop and describe it in your final report instead of changing it.
> - Preregister params in META from the source or first principles BEFORE the first run. Every rescore is counted in the global multiple-testing ledger; fix genuine bugs at most once; never tune on validation; a rejected idea stays rejected.
> - Mechanism first: each file must state who pays you and why it should persist. Prefer published, economically motivated effects plus a few original ideas. One mechanism per file — no parameter sweeps dressed up as ideas.
> - Run each with the docker command from lab.md using --workers 2 (other agents share this 10-core machine). The first run of a container may take ~20s to start.
> - Be suspicious of anything too good (e.g. daily Sharpe > 1.5 with alpha t > 4): look for look-ahead, survivorship, a stale/forward-filled price, or a data error before believing it, and say what you checked.
> - Never print or copy raw data rows into the repo. Never run `algua lab judge` (reserved for the orchestrator). Do not commit; the orchestrator commits.
> - Finish by writing docs/research/lab-campaign-1/<prefix>.md: one table row per hypothesis (id, one-line mechanism, source, verdict, train Sharpe, train alpha t, validation Sharpe, placebo p, failed checks) followed by 3-6 bullet LESSONS — what this area taught us about where edge is and isn't, and which follow-up directions look most informative (not more parameter variants).
> - Final message: the table summary, any survivors with your skepticism check, any suspected lab bugs, in under 400 words.
