# Fake ideas with market and stop entries

## Preregistration

**Committed 2026-12-18, before any fake idea with a market or stop entry was scored.** The engine now has market
and stop entries (`funnel-engine-2`, `algua/funnel/engine.py`). The screen's bar of 2.70 was set on fake ideas that
entered with a limit ([result](2026-12-16-funnel-fake-ideas-result.md)). Question: with the other two entries, how
often does a worthless idea pass the screen?

**The run.** The preregistered fake-idea run ([preregistration](2026-12-16-funnel-fake-ideas-preregistration.md)),
unchanged except in three ways:

1. The fake idea enters with a market order, or with a stop order 10% of the average daily range past the decision
   close (`beyond`, a setting the screen's nearby check moves like any other).
2. No fixes (`--rounds 0`): `MAX_FIXES` is 0, so the screen at zero fixes is the only rate that decides anything.
3. Worthless cells only, 1,000 ideas in each of the six (`--power 0`). Each entry type has its own seeds.

Command, on the research server, research panel 2010-06 to 2023-11:
`algua funnel fakes --out <file> --ideas 1000 --power 0 --rounds 0 --entry market` (and `--entry stop`).

**Rule.** The same bound as before: in every cell, the one-sided 95% upper bound of the share passing the screen must
be at most 2%. If a cell is above it, this note says so and the bar is not changed here: that is the owner's call.

**Reported, never used to choose:** the share passing the first test, and the imitated exam for the ideas that pass.

## Result

Run on the research server from 2026-12-18 17:02 UTC, code at `3cf62210` (the preregistration commit), one process
per entry type at Nice 19. Later commits on the branch rename a variable and add checks. To confirm they play the same
fills, 40 finished ideas (20 per entry type, 12 of them among those that passed the screen) were scored again on
`6fa96e0b`: all 40 rows came back identical. Counted 2026-12-19 02:17 UTC.

**Answer: in every cell, a worthless idea with a market or stop entry passes the screen as rarely as one
with a limit. Every 95% upper bound is under the 2% limit, the highest 1.44%. The bar stays at 2.70.** The sixth cell
(a signal every day, a group of markets) was stopped a third of the way through, also under the limit: see Limits.

Share passing the screen at zero fixes, with the one-sided 95% upper bound in brackets. The limit column is the
[preregistered run](2026-12-16-funnel-fake-ideas-result.md).

| Signal on | Markets | Limit | Market | Stop | Market: first test | Stop: first test |
|---|---|---|---|---|---|---|
| 10% of days | one | 0.4% (0.9%) | 0.4% (0.91%) | 0.2% (0.63%) | 72% | 10% |
| 10% | group | 0.2% (0.6%) | 0.2% (0.63%) | 0.5% (1.05%) | 92% | 90% |
| 30% | one | 0.1% (0.5%) | 0.5% (1.05%) | 0.8% (1.44%) | 88% | 90% |
| 30% | group | 0.4% (0.9%) | 0.2% (0.63%) | 0.2% (0.63%) | 99% | 99% |
| every day | one | 0.1% (0.5%) | 0.4% (0.91%) | 0.2% (0.63%) | 96% | 98% |
| every day | group | 0.2% (0.6%) | 0.3% (1.43%), 329 ideas | 0.0% (0.90%), 330 ideas | | |

1,000 ideas a cell unless stated.

- **The imitated exam** (500 sessions of fresh coins for each idea that passed): 5 of the 5,000 finished market ideas (0.1%) and none
  of the 5,000 stop ideas passed it.
- **Expected by luck.** `algua funnel report` prints the luck share of the limit run's worst cell (0.4%, at most
  0.91%). The worst stop cell is 0.8%, at most 1.44%. For a batch of 50 stop ideas that is 0.4 to 0.7 passes by luck,
  not 0.2 to 0.5. The owner chose on 2026-12-19 that the report uses the worse figure: since then each tested
  idea counts at the worst figure among the entries its code names (market 0.5%, at most 1.05%; stop 0.8%, at most
  1.44%; an entry the code does not fix counts as stop), in `algua/funnel/luck.py`.
- **Few stop ideas on 10% of one market's days pass the first test** (10%, against 72% with a market entry). A stop
  order 10% of the range away often does not fill, so most of them trade on fewer than 20 days a year.

## Limits

- **The sixth cell was stopped early.** A fake idea that signals every day in a group of up to eight markets takes
  three to six minutes on the server's two shared cores, so 1,000 of them would take two to four days for each entry
  type, and the two runs were slowing the rest of the server. The owner chose on 2026-12-19 to stop them and accept
  the result as it stood: 1 of 329 market ideas and 0 of 330 stop ideas passed the screen. Both upper bounds are
  under 2%, but they rest on a third of the planned ideas. The files stay in `/home/algua/scratch/entry-fakes-3cf62210/`
  on the research server, and a rerun resumes where the runs stopped.
- **The screen has changed since the run.** It ran on the funnel-1 screen. Main has since added the 2R rule
  (funnel-3), four kill-only checks (funnel-4) and the validation-year check before the exam (funnel-5). The new
  checks can only stop more ideas. The 2R rule also changes the fake ideas themselves: a target is now at least twice
  the stop, and the 25/25 size no longer exists. So the rates above describe the old screen. For the current screen
  they are most likely upper estimates, but that was not measured.
- No fixes were tried, so these rates say nothing about a future `MAX_FIXES` above 0.
- A stop entry's level is one setting, 10% of the range. Other levels were not tried.
- As in the limit run, a fake idea beats random timing more easily than a worthless real one: the random trades it is
  compared with pay costs. A market or stop entry pays one more slippage on its fill, so this matters slightly more
  here. The shares are upper estimates.
- These ideas do not count in the trial ledger: a coin gives their side.
