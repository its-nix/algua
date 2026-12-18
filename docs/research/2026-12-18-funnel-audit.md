# Audit of the funnel: where it can say "no" to a real edge or "yes" to luck

**Answer: the funnel is honest about what it measures, but it tests some ideas with the wrong entry order
and cannot see small edges in ideas that trade rarely.** Seven defects matter for finding strategies that make
money: four would hide real edges and three would let luck through. Separately, the owner's 2R rule has no check.
For the published same-day effects already tested, the entry order would not have saved them: their gross
edge was under one round trip of taker cost (the [intraday momentum cost check](2026-12-14-intraday-momentum-cost-check.md)).
Whether defects 1 and 4 hid an edge in any of the 41 funnel ideas is not known.

How it was done, 2026-12-18: two research agents compared the funnel with an outside methodology playbook
(private, so not quoted here) and made 43 claims. A third agent checked every claim against the code without reading anything sealed or opening an exam
record. It ran no test; its only runs were `uv run algua trials count` and calls to the lab's
`deflated_sharpe`. It read commit `7f5994cf`, whose `algua/` code is identical to `c9861c38` on main; the
line numbers below were rechecked on main. 37 claims hold
and 6 hold in part; none is wrong. This note changes no code and spends no trial.

## The defects, ranked

| # | Defect | Effect | Where | Smallest fix | Whose call |
|---|---|---|---|---|---|
| 1 | The only entry is a limit at the decision minute's close, filled when price later trades through it | False "no" for breakout, continuation, news-time and fix-time ideas: trades that run at once never fill, trades that turn against the signal do | `algua/funnel/engine.py:3-8, 26-37, 79, 96-100` | Add market and stop entries (next traded minute's open plus slippage; stop level or the open on a gap). A new engine version: re-run the fake-idea check for them first | Owner: the desk must match (rule 10) |
| 2 | The exam pools the sealed years with the research years. A research t of about 3.2 passes on any positive sealed sum; the sealed years carry about 12% of the information (note a) | False "yes": 37 of the 163 fake ideas that passed the screen also passed an imitated exam (at three fixes; the rate at today's zero fixes was never measured) | `algua/scoring/exam.py:8-19`, `algua/funnel/flow.py:194-197`, [fake-idea result](2026-12-16-funnel-fake-ideas-result.md) | Judge the sealed years alone against a bar fixed in advance, then report the zero-fix rate | Owner |
| 3 | No power or smallest detectable edge is printed with a "no" | False "no" for rare traders: at 2R wins, 40% hit rate and +0.2 R per trade, a rule trading on 20 days a year (the floor) over the training years gives an expected t of about 2.2, under the 2.70 bar | `algua/funnel/steps.py:28` (the floor), `algua/scoring/score.py:32` (the 2.70 bar); the power cells of the fake-idea run were never reported | Print the smallest detectable R per trade (2.70 × SD / √trades) beside every verdict; finish the power cells (note b) | Agent (reporting only) |
| 4 | Rules get the date only. The FOMC, CPI, payroll and auction dates in `algua/markets/event_dates.csv` never reach them, and writers are told to approximate ("payrolls: first Friday") | False "no" for calendar and event ideas, dated by rough rules | `algua/funnel/score.py:67-87`, `algua/funnel/prompts/desk.md:12-14` | Give rules `Day.events` (today's scheduled releases) and `Day.month_end` (from scheduled sessions, not the panel) | Owner: the desk must give rules the same fields (rule 10) |
| 5 | The validation year is not a screen check; it only feeds the exam's pooled t | False "yes": one check before the one exam goes unused (free only while the writers never see that year) | `algua/funnel/steps.py:24, 97` (the screen reads `TRAINING` only), `algua/funnel/flow.py:194-197` | Require net R above 0 in the validation year | Owner: it only tightens, but it decides which ideas reach the one exam |
| 6 | The lab's deflated Sharpe uses the raw count of every trial in every system (23,822 on 2026-12-18, `uv run algua trials count`) | False "no" for slow daily ideas: a yearly train Sharpe of about 1.6 is needed to pass (note c) | `algua/lab/evaluate.py:151-155`, `algua/scoring/checks.py:97-108` | Count effective independent trials (clusters of correlated results), keep the raw count for reporting | Owner (rule 4) |
| 7 | The writer model and its knowledge cutoff are not recorded | False "yes": a model that knows the sealed years can write an idea that fits them | `algua/funnel/ledger.py` | Record the model and cutoff with each submission | Agent (records only) |

The 2026-12-08 trend "no" in the lab stands despite defect 6: it also failed the placebo, the alpha t and the
validation years ([trend preregistration](2026-12-08-futures-trend-preregistration.md)).

## Also confirmed

- **The owner's 2R rule has no check.** The screen prints no win rate, average win and loss or payoff, so a
  rule under 2R is not flagged. Fix: add those fields and flag a payoff under 2. Agent for the fields (reporting only); owner if the flag should stop an idea.
- **No path risk in the funnel's output.** No worst day, drawdown or losing streak, which a funded account's
  daily and total loss limits need. The funded replay (`algua/futures/prop_replay.py`) is not a gate by
  design (`docs/PRD.md` §11, line 503: "a later, separate qualification"). It uses daily P&L only
  (`prop_replay.py:11-14`), reads the old idea ledger (`algua/cli/futures_research_cmd.py:145-154`), and
  does not list FTMO (`deploy/futures/prop_firms.yaml:5-6`). Fix: print the worst day, drawdown and longest
  losing streak with each screen result. Agent (reporting only).
- **Carry cannot be tested.** The files are Databento's continuous front series (`algua/markets/specs.py:108-110, 119-120`), and the panel keeps one contract a session (`algua/funnel/panel.py:58-62`), so a
  second month needs a data purchase (the owner's OK on the price).
- **No bad-print checks on the funnel's data path** (`algua/markets/minutes.py:86-90`,
  `algua/funnel/panel.py:43-55`): a single bad high can fill a target. Fix: count and flag minutes with an
  outsized range when the panel is built. Agent for the count; owner before any minute is dropped (rule 2).
- **Smaller ones:** the look-ahead check is sampled, the random-timing control is one draw, costs are stressed
  only at 1× and 2×, and there is no bootstrap interval on R per trade. Printing more of these is the agent's
  call; changing a check that decides a verdict is the owner's.

## Notes on the numbers

- a. About 3,640 research sessions and 500 sealed ones: the sealed share is about 500 / 4,140 = 12%. With a
  sealed mean of zero the pooled t is about √(3,640 / 4,140) = 0.94 times the research t, so a research t of
  3.2 gives about 3.0, the exam's bar (`EXAM_T`).
- b. 2R wins and 1R losses at a 40% hit rate: mean +0.2 R, standard deviation about 1.47 R. About 270 trades
  (20 a year over the training years, 2010-06 to 2023-11) give an expected t of 0.2 / 1.47 × √270 ≈ 2.2.
  The screen's t is on daily R over every session (`steps.py:34-37`); with one trade a day at most and 0 R on
  the other days, that t is about the same as this per-trade one.
- c. Computed with `algua.scoring.checks.deflated_sharpe` at 23,822 trials, 3,250 training days and normal
  returns: 1.59. At 300 trials the same function gives 1.24 to 1.44 (3,400 and 2,500 training days).

## Limits

The checker read code; it ran no test, so the effect sizes of defects 1 and 3 are arithmetic, not
measurements. The 37-of-163 rate is for three fixes; today's setting allows none. The playbook the claims came
from is not public, so its reasoning cannot be checked here; every claim kept above was checked against the code.
Where a claim held only in part, this note states only the part that held: the exam's fake-idea rate is
given for three fixes (defect 2), power was once stated for an older sealed-only test (defect 3), and the
lab's trend "no" stands on other checks (defect 6). Every file and line cited was reread on main at `c9861c38` for this note.
