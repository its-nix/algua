# One funnel, part 2: first test, refinement, screen and the fake-idea run

**Goal:** Steps 4 to 6 of the [approved spec](../specs/2026-12-15-one-funnel-design.md) for one idea file,
every attempt recorded, and proof that worthless ideas rarely get through.

**Not here:** the Drive sheet, who writes ideas and who picks fixes, the link search (part 3).

## Decisions

- **An idea file** holds `rule(day, p)`, `PARAMS` (whole numbers), `MARKETS`, and optionally `SIGNAL`
  (the parameter that sets how strong a signal must be, and +1 or -1 for the stronger way) and `REGIME`
  (`"calm"` or `"wild"`, if the card says so before any test).
- **Years:** early is 2010-06-06 to 2018-12-31, late is 2019-01-01 to 2023-11-25. The screen uses both. The
  year after that (to the sealed start) is recorded for the exam, never used to decide.
- **A fix is a name from a fixed menu** (`algua/funnel/fixes.py`), never free code. That is what lets the
  fake run try the same fixes, and it makes the refined idea its own source plus a list of names.
- **A fix is tried on both periods at once:** it must raise the early t and the late t, after costs, and
  leave 20 trading days a year. The refiner sees early numbers and, for the late years, only yes or no. A
  refused fix still uses up one of the three.
- **Wild day:** the market's 20-day average range is above the median daily range of its last 250 sessions.
- **Screen:** t of at least 2.70 over all training years after costs, at least 40 trades, and the existing checks
  (nearby settings mostly profitable, beats random timing, no single quarter, three of four blocks, calm and
  wild both profitable unless the idea or a fix names one). New for groups: still profitable without the
  best market. Shown, not checked: t at double costs, total without the best days.
- **Ledger:** one SQLite file. A source is frozen at its first test; the same name with other code is
  refused. Every setting scored is one row and counts in `algua trials count`. Rows are never rewritten.
- **Submit** takes parameters, markets and evidence from the ledger, only for an idea that passed.

## Tasks

1. `score.py`: calm or wild per market and day. `fixes.py`: the menu, `refine(rule, fixes, signal)`.
2. `steps.py`: first test, fix decision, screen, losing-trade report. Pure functions of scores.
3. `ledger.py`, `flow.py`, commands `algua funnel test | losses | fix | screen | submit | report`.
4. `fakes.py` and `algua funnel fakes`: the run in the
   [preregistration](../../research/2026-12-16-funnel-fake-ideas-preregistration.md). Commit that first.
5. Run it, write up the result, set the number of fixes and the expected-by-luck rate. Done: [no fixes](../../research/2026-12-16-funnel-fake-ideas-result.md).
