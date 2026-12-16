# Fake ideas through the one funnel: result

Rules: [preregistration](2026-12-16-funnel-fake-ideas-preregistration.md), committed before the run. Command:
`algua funnel fakes`, code at `af86c97b`, research panel 2010-06 to 2023-11. Later changes to this code do not move the
result: 271 of the ideas, 152 of which had passed a screen, were run again with the code that was merged, and every row
came back identical.

**Outcome: no fixes are allowed. The screen's bar stays at 2.70.** With even one fix, the 95% upper bound is over 2% in
three of the six cells. `MAX_FIXES` in `algua/funnel/flow.py` is 0.

## The 6,000 worthless ideas
Share passing the screen, with the one-sided 95% upper bound in brackets; 1,000 ideas a cell.

| Signal on | Markets | Passed first test | No fixes | 1 fix | 2 fixes | 3 fixes |
|---|---|---|---|---|---|---|
| 10% of days | one | 59% | 0.4% (0.9%) | 0.5% (1.1%) | 0.5% (1.1%) | 0.6% (1.2%) |
| 10% | group | 81% | 0.2% (0.6%) | 0.9% (1.6%) | 1.5% (**2.3%**) | 2.5% (**3.5%**) |
| 30% | one | 79% | 0.1% (0.5%) | 1.4% (**2.2%**) | 2.1% (**3.0%**) | 2.8% (**3.8%**) |
| 30% | group | 96% | 0.4% (0.9%) | 1.5% (**2.3%**) | 2.8% (**3.8%**) | 3.7% (**4.8%**) |
| every day | one | 92% | 0.1% (0.5%) | 1.0% (1.7%) | 2.4% (**3.4%**) | 3.4% (**4.5%**) |
| every day | group | 100% | 0.2% (0.6%) | 1.9% (**2.8%**) | 2.9% (**3.9%**) | 3.3% (**4.4%**) |

- All together: 0.23%, 1.20%, 2.03% and 2.72% for 0 to 3 fixes. One fix makes luck about five times as
  likely and three fixes about twelve times, even though each one must also help on 2019 to 2023.
- **Expected by luck:** without fixes the worst cell passes 0.4% of worthless ideas, and at most 0.9% with 95% confidence.
  `algua funnel report` shows both next to the number that passed. For a batch of 50 that is 0.2 to 0.5 passes: one
  pass may still be luck, which is why the exam follows.
- The imitated exam, at three fixes: 37 of the 163 that passed the screen also passed it.
- The first test stops few of these ideas because they earn exactly their costs, so they look good before costs.

## Not chosen, for the owner
The rule allows a higher bar only when zero fixes also fail. The same ideas show what bar each number of fixes would
need to meet the 2% limit: 3.00 for one, 3.10 for two, 3.25 for three. These were computed after the result was
seen. Whether fixes with a higher bar catch more good ideas than no fixes at 2.70 is for the power cells, below.

## Power
Ideas with a real edge (3,600, reporting only) are still running; their table is added here when they finish. They
cannot change the number of fixes.

## Limits
- The "every day" ideas traded about 90% of days: the code keeps the signal threshold at 10 or more.
- The fake refiner chose among the fixes that helped the early years, the only ones that could be kept. In a round without
  one it offered nothing.
- A fake idea beats random timing more easily than a worthless real one: its expected profit is zero, while the random
  trades it is compared with pay costs. This too makes the shares upper estimates.
- These ideas do not count in the trial ledger: a coin gives their side, so none can ever be picked as a strategy.
- The fake refiner takes the best-looking of 19 fixes every time. A refiner that needs a market reason would find less luck,
  so the shares with fixes are upper estimates.
- The run was stopped at 5,713 ideas by a two-hour limit on the machine and continued from the saved rows. Only counts were
  looked at before the 6,000 were complete.
