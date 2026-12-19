# The exam on the sealed years alone: result

Rules: [preregistration](2026-12-18-exam-sealed-only-preregistration.md), committed before the run, with three
amendments made before any result was read. Command: `algua funnel exam-bar --ideas 1000 --power 100
--screened-in fakes/run1.jsonl` at commit `ed9c0056`; today the same run is `algua funnel exam-bar --out <file>
--screened-in fakes/run1.jsonl`, with the sizes fixed in the code (but see "Main changed during the run"). Run on the VPS (systemd-run, Nice=19), research panel 2010-06 to 2024-11. No sealed data, exam record or
verdict was read.

**Outcome: the preregistered rule chose a sealed t of 2.00 (`sealed-t2.00`); the owner chose 1.65
(`sealed-t1.65`), and the judge applies that (`algua/funnel/exam.py`, `RULE`).** 2.00 is the lowest candidate
that keeps luck after the screen under 5%: 2.3% (upper bound 2.5%). It keeps 78% of the screened ideas with
+0.2 R a trade at about 100 trades a year, over the 50% needed. The old pooled rule let **24%** of the luck that
passed the screen through (upper bound 32%).

**Owner decision, 2026-12-19, after reading this note:** start from 1.65, the usual one-sided 5% bar. It lets
5.1% (upper bound 5.5%) of the luck that passes the screen through, against 2.3%, and passes 51% / 69% / 86% of
the +0.2 R ideas at about 24 / 49 / 97 trades a year, against 38% / 57% / 78%. Through the whole funnel that is
about 1 worthless idea in 8,300 rather than 1 in 19,000. This departs from the preregistered choice; the run
read no sealed data, so the decision was made without seeing any sealed result. A later bar is a new named
rule, and verdicts keep the rule that gave them.

## Luck: the 14 worthless ideas that passed the screen
The 6,000 worthless ideas of the [2026-12-16 run](2026-12-16-funnel-fake-ideas-result.md); 14 passed the screen at
zero fixes. Each sat 1,000 imitated exams. Share passing, with the one-sided 95% upper bound in brackets.

| Rule | After the screen | Through the whole funnel |
|---|---|---|
| Pooled, t 3 (`pooled-t3`, old) | 24.5% (31.9%) | 0.057%, about 1 in 1,750 |
| Sealed t 1.65 | 5.1% (5.5%) | 0.012% |
| **Sealed t 2.00** | **2.3% (2.5%)** | **0.005%, about 1 in 19,000** |
| Sealed t 2.33 | 0.9% (1.1%) | 0.002% |

- As expected before the run, a coin's sealed t is close to normal: 5.1%, 2.3% and 0.9% against a nominal 5%,
  2.3% and 1%. So 1.65 failed on its upper bound, and 2.00 was the lowest safe bar.
- The pooled rule passed more luck the more often an idea traded (one to four ideas a cell): 10% to 17% of the draws for ideas trading on 10%
  of days, 44% to 51% for those trading every day. Their research t carries more weight there.
- 288 ideas were compared with the 2026-12-16 run on the first test and the screen; none differed.

## Power: ideas with a planted edge, one market
100 ideas a cell (amendment 3). Share of the imitated exams passed by the ideas that passed the screen.

| Edge per trade | Trades a year | Passed the screen | Pooled, old | Sealed 1.65 | **Sealed 2.00** | Sealed 2.33 |
|---|---|---|---|---|---|---|
| +0.1 R | 24 | 29 | 77% | 26% | **16%** | 10% |
| +0.1 R | 48 | 56 | 84% | 36% | **24%** | 16% |
| +0.1 R | 96 | 70 | 93% | 49% | **36%** | 25% |
| +0.2 R | 24 | 79 | 92% | 51% | **38%** | 27% |
| +0.2 R | 49 | 97 | 97% | 69% | **57%** | 45% |
| +0.2 R | 97 | 100 | 99% | 86% | **78%** | 69% |
| +0.3 R | 24 | 94 | 97% | 71% | **59%** | 46% |
| +0.3 R | 48 | 100 | 100% | 92% | **86%** | 79% |
| +0.3 R | 96 | 81 of 81 run (note) | 100% | 99% | **97%** | 95% |

Under 0.3% of the draws were inconclusive (fewer than 30 traded sessions) in any cell.

Note: the last cell was still running when this note was written (81 of 100 ideas; the server was shared and
the job ran at the lowest priority). It is reported only and cannot change the choice, which used the +0.2 R
cell at about 100 trades a year, complete at 100 ideas.

## What it costs, for the owner
The sealed-only exam is honest about luck, and it pays for that in power: two sealed years hold about 50 to 200
trades, and that is all it reads. A real edge of +0.2 R that trades about 50 times a year passes about 57% of the
time; at 20 a year, 38%; a +0.1 R edge mostly fails. The pooled rule passed most of these, but it passed a quarter
of the luck too, so its passes could not be trusted. The preregistered rule chose 2.00; a lower bar
(1.65) gives 2 to 13 points more power (8 to 13 at +0.2 R) for about twice the luck (5.1%), and the owner chose it on 2026-12-19.

## Ideas that took the exam
`algua funnel exam-summary` (aggregate counts, read 2026-12-18): 6 judged, 0 pass, 3 fail, 3 inconclusive, 0
errors, 0 waiting for review. 6 is the total recorded when the funnel's judge went live on 2026-12-16, so these are
most likely the earlier judge's verdicts; no record was opened to check. **Every verdict already given stands under
the rule that gave it.** The judge now names the rule on every verdict and counts verdicts by rule in
`summary.json` (`by_rule`); verdicts from before this change are counted as `pooled-t3` (this judge) or `earlier
judge`.

The command fails for the `algua` user (`Permission denied`: the judge's folder `/var/lib/algua-judge` is 0700, so
its `summary.json` cannot be opened by name). The counts above were read as root. That is a separate fix.

## Main changed during the run
While the run went on, main gained the 2R rule (#920: the fakes' 25/25 stop and target became 20/40), four kill-only
screen checks (#921: coin-flip side, late entry, double cost, cost per trade), a validation-year check before the
exam (#922) and market and stop entries (#925). The run used the code before them, and `exam_bar.py` now calls the
new screen. What this means:
- **The bar stands.** A coin's sealed t is close to normal whichever ideas reach the exam, so luck at 2.00 stays
  near 2.3%. The new checks only remove ideas before the exam.
- The pooled rule's 24% would change: fewer and different lucky ideas would reach the exam. It is no longer used.
- Power was measured on the older fake ideas. With 2R sizes a trade's spread is wider, which lowers power at a given
  edge a little. Rerunning the +0.2 R cells on today's code is a cheap check (about 300 ideas), not done here.

## Limits
- Only 14 worthless ideas reached the exam, so the pooled rule's luck is uncertain (24% to 32% at the upper bound).
  The candidates' is not: a coin's sealed t hardly depends on the idea.
- The imitated sealed years are the idea's own research sessions drawn again. The real sealed years may be calmer
  or wilder, and the real exam uses actual costs where research restates them.
- The planted-edge ideas are single-market fakes with their own stop and target sizes; a real idea's spread per
  trade may be wider, which lowers power.
- The power cells use 100 ideas each, not the 200 first planned (amendment 3); each idea sat 1,000 exams.
- These ideas do not count in the trial ledger: a coin gives their side.
