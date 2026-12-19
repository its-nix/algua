# Funnel batch 1: what the EDA pages show (2026-12-19)

The first run of `algua funnel eda --batch` on the VPS, over the 41 ideas in the funnel's ledger
(the 2026-12-16 batch and the 2026-12-17 retest: [batch 1](2026-12-16-funnel-batch-1-result.md),
[retest](2026-12-17-funnel-retest-result.md)). Training years only (2010-06-06 to 2023-11-26),
after costs. It decides nothing and changes no verdict: 41 ideas, 4 passed the first test, 0 passed
the screen, as recorded. Pages and their JSON stay in the VPS data folder.

## Counts

- 40 of 41 ideas traded; median 285 filled trades each over the training years.
- **R per trade:** median -0.09 net. 8 of 40 were above 0.
- **Payoff** (average win over average loss): median 1.18. None reached 2. Median win rate 41%.
- **Cost per trade:** median 0.058R; 8 of 40 above the screen's 0.1R limit.
- The screen's recorded failures (one idea can fail several): profit before costs 34, beats random
  timing 23, trades enough 21, t at the bar 4.

## Patterns the pages flag (out of 41)

| Pattern | Ideas | What it means |
|---|---|---|
| Aims under 2R | 40 | Written before the 2R rule (funnel-3); the funnel would refuse them today |
| A coin flip for the side does as well | 26 | The direction the idea picks adds nothing |
| Time exits trim the wins | 23 | More trades end by time than at the target, and the payoff is under 2 |
| Only calm or only wild days pay | 9 | A regime bet, not the stated cause |
| Costs over 0.1R a trade | 8 | Stops too tight for the market's costs |
| Profitable before costs, losing after | 6 | Costs eat the edge |
| Only the longs make money | 4 | Possibly a rising market, not the signal |
| Mostly stopped out | 3 | Over 60% of trades end at the stop |
| Short side only, or late entry fades | 1 each | |

The four best by R per trade are all gold ideas (+0.10R to +0.27R a trade; the best has 5 trades,
the next 23). None has a payoff of 2.

## Lessons for the next cards

1. **The side is the problem, not only costs.** In 26 ideas a coin choosing long or short did as
   well, so most stated causes did not pick the direction. The coin-flip check (funnel-4) now stops
   these at the screen.
2. **Time exits break 2R.** In 23 ideas more trades ended by time than at the target, with a
   payoff under 2 (median payoff over all ideas 1.18). Since funnel-3 the screen needs a measured
   payoff of at least 2 (`payoff_at_least_2r` in `algua/funnel/steps.py`), so cards need targets
   that can be reached within the session, or no early time exit.
3. **Stops that look too tight for the market's costs**, per the flag, in 8 ideas.
4. Gold leads, but on few trades and under 2R. A gold idea is worth a new card only with a 2R
   target and enough trades a year (the screen needs 40 over the training years at least).

## Limits

- All 41 ideas predate the 2R rule, so the EDA replays them with that check off (PR #924). Today's
  funnel would refuse 40 of them at their first trade.
- The VPS was shared with two fake-idea runs, so the batch took about two hours (about a minute an
  idea alone, three under load). Each idea reloads the panel in its own jail; a batch that reuses
  one jail is a follow-up.
- Patterns are flagged by fixed rules over each idea's own trades. A pattern is a reason to look,
  not proof; parts with under 20 trades mean little.
