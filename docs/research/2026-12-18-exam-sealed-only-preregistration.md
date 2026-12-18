# The exam on the sealed years alone: preregistration

**Committed 2026-12-18, before any idea of this run was scored.** Question: at what bar should the final exam
judge the sealed years on their own, so that luck which passed the screen seldom passes the exam, while a real
edge still does? The owner approved the direction on 2026-12-18; the bar comes from this run, never from sealed
data.

## Why
The exam today (`pooled-t3`, `algua/scoring/exam.py`) passes an idea on a positive sealed sum and a t of at
least 3 over the research and sealed sessions pooled. The sealed years are about 12% of those sessions, so a
research t of about 3.2 passes on any positive sealed sum ([funnel audit](2026-12-18-funnel-audit.md), defect
2). In the [fake-idea run](2026-12-16-funnel-fake-ideas-result.md), 37 of the 163 worthless ideas that passed
the screen at three fixes also passed an imitated exam. The rate at today's zero fixes was never measured.

## The new rule
`sealed-t<bar>`: net R over the sealed sessions above zero, and the t of daily R over the sealed sessions alone
(days without a trade count as zero) at least the bar. Under 30 separate sealed days with a filled trade it
stays *inconclusive*. The research evidence no longer counts: it already decided the screen. Every verdict
names its rule; the old rule stays, under its name, to work out past verdicts again (rule 5).

**Candidate bars:** 1.65, 2.00 and 2.33 (one-sided 5%, 2.3% and 1% under a normal approximation).

## The ideas
Fake ideas from `algua/funnel/fakes.py` through the real scorer, first test and screen, at **zero fixes**
(`MAX_FIXES` is 0). Research panel 2010-06 to 2024-11. Command: `algua funnel exam-bar`
(`algua/funnel/exam_bar.py`), run on the VPS.

| Ideas | Cells | Per cell |
|---|---|---|
| Worthless: a coin for the side, zero profit after costs | the six of the fake-idea run (signal on 10%, 30% or every day; one market or a group) | 1,000, seeds 0 to 999: the ideas of the 2026-12-16 run (amendment 1) |
| Planted edge: +0.1, +0.2 or +0.3 R per filled trade | one market; signal on 10%, 20% or 40% of days | 100, new seeds (amendment 3) |

A pilot on seeds outside this run measured only the filled trades a year and the seconds per idea: about 23, 47
and 96 trades a year in the training years for 10%, 20% and 40%. These stand for about 20, 50 and 100 trades a
year. The run reports each cell's own median.

## The imitated exam
For an idea that reaches the exam, 1,000 imitated exams. Each draws 500 of the idea's own research sessions
(training and validation years) with fresh coins for the side; a planted edge stays. Every rule, the old one
and each candidate, marks the same 1,000 draws. A draw with fewer than 30 traded sessions is inconclusive,
never a pass.

- Worthless ideas sit it only if they passed the screen.
- Planted-edge ideas sit it once they passed the first test, so that the exam's power can also be read on its
  own.

## What is measured
- **Luck after the screen:** over the worthless ideas that passed the screen, the mean share of their draws
  that pass, all six cells together; its one-sided 95% upper bound by resampling those ideas 10,000 times.
- **Power:** over the planted-edge ideas of a cell that passed the screen, the mean share of draws that pass.

## The rule for choosing
1. Take the lowest candidate bar whose upper bound on luck after the screen is at most **5%**.
2. It is chosen only if it is **useful**: it passes at least **half** of the draws of the screened ideas with
   +0.2 R a trade at about 100 trades a year (the 40% cell).
3. If no candidate meets step 1, or the bar from step 1 fails step 2, nothing is chosen. The table goes to the
   owner as a trade-off, and the judge keeps its current rule until the owner decides.

`exam_bar.choose` implements this rule and the run prints its answer.

## Expected, written before the run
- With a coin, the sealed t is close to normal, so luck after the screen should sit near 5%, 2.3% and 1% for
  the three bars. If so, 1.65 fails step 1 on its upper bound and 2.00 is the likely bar.
- A trade of these fakes has a spread of about 1 to 1.5 R. At +0.2 R and about 190 sealed trades, the expected
  sealed t is about 1.8 to 2.8, so the power at 2.00 should lie between about 40% and 80%. Step 2 can go either
  way.
- The pooled rule should pass far more luck than any candidate, and more planted edges.

## Reported, never used to choose
The pooled rule's luck and power; the shares inconclusive; the first-test and screen counts; power with the exam
alone (every idea that passed the first test) and through the whole funnel (screen and exam over every idea of
the cell); every cell's trades a year.

## Limits, known in advance
- The imitated sealed sessions are the idea's own research sessions drawn again, so they share their markets and
  years; the real sealed years may be calmer or wilder.
- Research costs are restated at one index level; the real exam uses actual costs. A fake earns exactly its
  research costs, so this run cannot see that difference.
- Fake ideas do not count in the trial ledger: a coin gives their side, so none can ever be picked as a strategy.
- No sealed data, exam record or verdict is read for this run.

## Amendment 1 (2026-12-18, before any result was read)
The run started with 2,500 worthless ideas a cell. Six minutes in, another agent's run was sharing the server's
two cores and 81 rows were done: at that rate 2,500 a cell would take about a day. The run was stopped (89 rows) and
restarted with **1,000 a cell**, the same 6,000 ideas as the 2026-12-16 run, of which 14 (0.23%) passed the
screen at zero fixes there. Only the number of rows had been seen; no row was opened. The rows already written
are kept: they belong to seeds 0 to 999 of the first cell. With about 14 ideas after the screen, the upper bound
on the pooled rule's luck will be wide; the candidate bars' should not be, because a coin's sealed t hardly
depends on which idea it is.

## Amendment 2 (2026-12-18, before any exam result was read)
Even at 1,000 a cell the shared server needed about eight more hours. The worthless ideas are exactly those of
the 2026-12-16 run, so their first test and screen at zero fixes are taken from that run's rows
(`fakes/run1.jsonl` on the server): 14 of the 6,000 passed the screen there. Only those 14 are scored again here,
through the first test, the screen and the imitated exam; the planted-edge ideas are all scored as planned.

The code changed in small ways after that run, so before this switch the first 268 rows of this run (seeds 0
to 267 of the first cell) were compared with it on the first test and the screen only, and all 268 agreed.
The run also prints the same comparison for every idea it scores (`earlier_run`); any difference is reported.
Nothing about the exam had been read: the comparison opened the first-test and screen flags only.

## Amendment 3 (2026-12-18, before any result was read)
The planted-edge ideas ran at about 3 a minute: a strong edge passes the screen and then needs its
eight nearby settings scored. After 760 rows, 200 a cell would need about seven more hours. **The power cells use
the first 100 seeds of each cell** (seeds 0 to 99 of the cell). Rows already written for later seeds stay in the file and
are left out of the table. Each idea still sits 1,000 imitated exams, so the power of a cell is a mean over up
to 100 ideas. Only the number of rows had been seen.
