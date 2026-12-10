# Research screen v3: preregistration

**Committed 2026-12-10, before the outcome bank or any v3 calibration run exists.** Design:
[volatility-sized measurement](../superpowers/specs/2026-12-10-volatility-sized-measurement.md).

**What had been seen before writing this:** the v1 and v2 ledger results in fixed ticks and dollars,
the v2 calibration, and toy simulations with normal returns that compared ways to choose settings and
exam rules. No idea has been scored in R or with ADR-sized stops.

## Outcome bank
The unchanged minute simulator is run once for every combination below, on every train and
validation session with at least 20 prior sessions. It stores net R.

- **Decision bars:** 30, 45, …, 225 (14 times, 09:00 to 12:15 CT). **Sides:** long and short.
- **Fills:** an unfilled entry is a signal worth 0 R. Edges below are per signal.
- **Payoffs** (share of ADR):

| Payoff | Stop | Target | Trail |
|---|---|---|---|
| even | 25% | 25% | none |
| double | 25% | 50% | none |
| trend | 25% | none | 50% |

- **Exit variants:** base; stop × 2/3 and × 3/2; and target × 2/3 and × 3/2 (trail for `trend`).

## Fake ideas
Each fake idea trades a share **f** of sessions at a random bank minute. With probability **q** it
takes the side that did better at the base exit, otherwise the worse one.

It has nine settings:
- the base;
- the four exit variants, on the same trades;
- four signal variants. On each session a variant follows the base plan with probability
  **overlap**, and otherwise an independent plan with the same f and q.

| Cell dimension | Values |
|---|---|
| f | 0.08, 0.3, 1.0 |
| payoff | even, double, trend |
| overlap | 0.3, 0.6, 0.9 |

- **Null:** q is solved per payoff so the best of the five exits has an expected net R of exactly zero
  on the train bank. No setting then has an edge.
- **Power:** q is solved so the base setting earns +0.05, +0.10, +0.15 or +0.20 R per trade after costs.
- **Runs:** 2,000 per null cell and 1,000 per power cell, seeded.

Each run goes through the same code as a real idea: keep the best of nine by train t, then apply every
v3 check. The random control takes the same minute, side and exit on the matched peer session.

## How T\* is chosen
T\* is the smallest value on a 0.05 grid in [1.00, 4.50] at which every one of the 27 null cells has a
screen pass rate whose one-sided 95% Clopper–Pearson upper bound is at most 2%. If none exists, v3 is
not adopted.

**Reported, never used to choose T\*:**
- power in every power cell, and the pass rate of each check;
- the whole pipeline: sealed sessions are imitated by 500 draws with replacement from the bank, then
  the exam (positive, and t ≥ 3 over all sessions) is applied.

## Afterwards
1. Record T\*, the null bounds and the power table here and commit them.
2. Only then adopt v3 and re-score the ledger once.
3. T\* and the checks stay fixed until a new preregistration.

## Result
Not run yet.
