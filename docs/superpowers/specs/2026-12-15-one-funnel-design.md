# One funnel: from idea to passed exam

**Status: approved by the owner on 2026-12-15,** including ideas in Google Drive and the rewording of
`AGENTS.md` rules 12 and 13. It replaces the idea loop of the [December
funnel](2026-12-08-self-improving-futures-funnel.md).

## Why

Of the first 857 ideas, 6 passed the screen, which is what luck gives, and none passed the exam.
Ideas went straight to code, earned less than they cost to trade, and nobody studied their losing
trades. The owner wants more creative ideas, refinement on training data, and one flow. The
destination is funded accounts.

**Not now:** slow strategies (next, under the same 2.70 bar), outside data such as weather,
combining weak strategies, Nasdaq (we hold no exam-period data for it), any purchase, live trading.

## The flow

| Step | What happens | Moves on when |
|---|---|---|
| 1. Create | A model pitches 20 one-line ideas; a different model picks the 3 newest that say who pays us | picked |
| 2. Make the case | A short card, before any code | gain per trade of at least 3 times the cost; trades 20 or more days a year |
| 3. Attack | A different model tries to prove it broken | no proven defect |
| 4. First test | 2010 to 2018 | profit before costs with t of at least 1, and better than random timing |
| 5. Refine | Study the losing trades; at most 3 fixes | each fix also helps in 2019 to 2023 |
| 6. Screen | All training years, after costs | t of at least 2.70 and the existing honesty checks |
| 7. Exam | Sealed years, once, by the blind judge | today's rule, with the 30 trades on separate days |
| 8. Paper, then funded | The owner's track | the owner |

A failure becomes a one-line lesson for step 1. Exam results never do.

**Trades:** open any time from 17:00 Chicago the evening before, flat by 15:00, as funded accounts
require. **Markets:** S&P, 10-year notes, crude, natural gas, gold, copper, euro and yen. The card
names its markets before any test.

## Ideas live in Google Drive

One private Sheet, **Ideas**, one row per idea: the pitch, the card, the step it reached, why it
stopped, and the lesson. The owner reads it anywhere and adds an idea by typing a row; that idea
enters at step 2.

- The funnel reads and writes the Sheet as it runs. The models never hold the Google sign-in; the
  script that runs them does.
- **When an idea is first tested, its card and code are frozen** and a copy goes to the same Drive
  folder. Editing the row later changes nothing; a changed idea is a new row. This is what keeps a
  tested idea from quietly changing.
- Scores stay in the server's ledger, which counts every attempt. The Sheet shows them.
- No market prices and no exam verdicts go into Drive.
- The small Drive connector built in November is restored from git history, not rewritten.

The public repository gets only each batch's counts and lessons. Rules 12 and 13 of `AGENTS.md` are
reworded to match.

## Where ideas come from

Equal shares: **unexpected links**, who is forced to trade, our own failures, papers and videos, and
other fields (biology, traffic, insurance). Writers see statistics from 2010 to 2018 and past
lessons, never prices or later years. "Sounds unlikely" is never a reason to reject.

**Unexpected links.** A program compares what is known now with what each market does next, on 2010
to 2018 only, across the data we already hold. The same search on scrambled data shows how many
links luck gives. A writer must explain a link before it becomes a card. Because the early years
found it, it must also prove itself on 2019 to 2023, which are opened for it once, at step 6, and
not during refinement.

## Refinement

A report splits losing trades by hour, calm or wild market, trend, and how the trade ended. Four
kinds of fix are allowed, each with a market reason:

1. trade less (a daily limit, or certain hours only);
2. only calm or only wild markets;
3. another stop, target or exit time;
4. a stronger signal before entering.

Refinement replaces today's search over nine settings. Nearby settings then only check stability.
Every attempt is counted.

## Keeping it honest

1. The new engine must give the same results as today's on the ideas already scored. The judge uses
   the same code.
2. Worthless fake ideas (zero profit after costs) and scrambled links run through steps 4 to 7, with
   a refiner that always takes the best-looking fix. At most 2% may pass the screen. If more do, we
   allow fewer fixes, and only then raise the bar. It never goes below 2.70. This run also sets the
   2019 to 2023 bar for links. **Result, 2026-12-16:** [no fixes](../../research/2026-12-16-funnel-fake-ideas-result.md);
   step 5 waits for a change the owner approves.

**First batch: 50 cards, then stop.** The question is whether their average result before costs on
2019 to 2023, as first written, beats random ideas (zero). If not, we change the approach instead of
running more. One screen pass is about what luck gives, so it is not success.

## Build order

1. Engine and judge: eight markets and the longer day.
2. Refinement and the fake-idea run.
3. The Ideas Sheet, steps 1 to 3 and the link search. Then the first batch.

Everything else is the builder's choice, reusing the current simulator, scorer, judge, model runner
and ledger.
