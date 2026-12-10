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
**Run 2026-12-10** on the VPS at the deployed commit `8d25dcd3`: 3,501 sessions (3,250 train), fill rate
98.7%, 54,000 null and 108,000 planted runs. **T\* = 2.70.** Every cell is in
[the result file](2026-12-10-screen-v3-calibration.json.gz).

- **False passes:** 0.67% of zero-edge ideas pass the screen on average. The worst cell (even, f 0.08,
  overlap 0.6) has an upper bound of 1.97%. 0.17% pass the screen and the exam.
- **Power,** over the nine payoff and overlap cells in each row:

| Share of days traded | Planted net edge | Passes screen: mean (range) | Passes screen and exam: mean (range) |
|---|---|---|---|
| 8% | none | 1.0% (0.4–1.5) | 0.2% (0.1–0.4) |
| 8% | +0.05 R | 7.7% (3.1–14.4) | 3.1% (1.1–6.6) |
| 8% | +0.10 R | 27.8% (10.4–51.6) | 16.3% (4.7–32.2) |
| 8% | +0.15 R | 57.9% (28.6–91.4) | 42.6% (16.9–73.0) |
| 8% | +0.20 R | 81.4% (52.9–99.1) | 67.8% (39.4–90.5) |
| 30% | none | 0.7% (0.2–1.3) | 0.2% (0.0–0.4) |
| 30% | +0.05 R | 25.9% (11.5–44.5) | 15.4% (5.1–28.8) |
| 30% | +0.10 R | 79.2% (52.1–97.6) | 67.0% (39.5–89.7) |
| 30% | +0.15 R | 98.2% (92.0–100.0) | 92.7% (83.4–98.2) |
| 30% | +0.20 R | 99.9% (99.0–100.0) | 97.9% (95.9–99.8) |
| 100% | none | 0.3% (0.0–0.8) | 0.1% (0.0–0.2) |
| 100% | +0.05 R | 61.8% (38.2–79.8) | 52.5% (30.1–71.4) |
| 100% | +0.10 R | 98.8% (95.3–100.0) | 96.3% (91.1–99.3) |
| 100% | +0.15 R | 100.0% (100.0–100.0) | 99.7% (99.4–100.0) |
| 100% | +0.20 R | 100.0% (100.0–100.0) | 100.0% (99.9–100.0) |

**What the bank shows about costs.** A random trade lost about 0.18 R in 2012–13 and 2017 and about 0.05 R
in 2020–24. Fees and one-tick slippage are fixed in ticks, while the index, and so the range, was several
times smaller. An edge worth +0.10 R today therefore averages much less over train. A read-only estimate at a 25% stop puts
costs at 0.088 R per trade over train against 0.039 R over the last 250 research sessions. With costs
restated as a share of price at the November 2024 index level, train falls to 0.032 R.

**Not adopted.** The owner chose to restate costs (amendment 1), so this T\* was never used.

## Amendment 1: costs at one index level
**Committed 2026-12-11, before the second bank or its calibration exists.** Owner decision of the same
day. No real idea has been scored in R.

**Known when writing this:** the first result above, including its cost estimate. This change is
expected to make passing easier for real edges. It is made because the question is whether a strategy
makes money at today's costs, not whether it did in 2012.

- **Rule:** in research scoring, a trade's fees and exit slippage are multiplied by its entry price
  divided by **5,900 index points**, and never by more than 1. Everything else in the simulator stays:
  which orders fill, exit prices before slippage, and the rule that a limit fills only on trade-through.
- **Reference:** 5,900 is the mean close of the last 20 research sessions, to the nearest 100 points.
  It stays fixed.
- **Applies to** fake ideas, real ideas and random controls, through one function (`screen_v3.net_r`).
- **Does not apply to** sealed sessions in the final exam, paper or live results. They keep actual costs.
  The calibration's imitated sealed sessions are drawn from the bank, so they carry restated costs.
- **Unchanged:** payoffs, cells, seeds, runs, checks and the rule that chooses T\*. The new bank is
  `bank-v2`. Its T\* replaces 2.70 whether it is higher or lower.

**Limits.** This assumes strategies' moves scale with price, as the range has roughly done. Ticks
were coarser relative to price in early years, so fills there stay slightly pessimistic. Research R is
no longer the money an account would have made in those years, and reports must say so.

## Result 2 (adopted)
**Run 2026-12-10 22:52–23:22 UTC** on the VPS at commit `2fde29af`, which holds amendment 1: 3,501 sessions
(3,250 train), 54,000 null and 108,000 planted runs. **T\* = 2.70, the same as before.** Every cell is in
[the result file](2026-12-11-screen-v3-calibration-2.json.gz).

- **False passes:** 0.73% of zero-edge ideas pass the screen on average. The worst cell (double, f 0.08,
  overlap 0.6) has an upper bound of 1.91%. 0.15% pass the screen and the exam.
- **Power** is close to the first run's for the same planted edge. Restating costs does not make the
  screen easier. It changes how much of a strategy's gross edge is left to find in early years.

| Share of days traded | Planted net edge | Passes screen: mean (range) | Passes screen and exam: mean (range) |
|---|---|---|---|
| 8% | none | 0.9% (0.2–1.4) | 0.2% (0.1–0.3) |
| 8% | +0.05 R | 7.6% (3.3–14.6) | 3.0% (1.0–6.7) |
| 8% | +0.10 R | 28.0% (10.3–53.2) | 15.7% (4.4–31.3) |
| 8% | +0.15 R | 58.1% (29.0–91.0) | 41.2% (16.9–72.4) |
| 8% | +0.20 R | 81.9% (54.3–99.6) | 67.7% (40.1–91.4) |
| 30% | none | 0.8% (0.2–1.2) | 0.2% (0.0–0.2) |
| 30% | +0.05 R | 27.1% (12.8–49.9) | 14.6% (5.9–29.7) |
| 30% | +0.10 R | 81.3% (55.2–99.1) | 67.2% (39.6–90.2) |
| 30% | +0.15 R | 98.6% (93.4–100.0) | 92.8% (84.4–97.8) |
| 30% | +0.20 R | 99.9% (99.6–100.0) | 97.9% (95.9–99.7) |
| 100% | none | 0.5% (0.2–0.9) | 0.1% (0.1–0.2) |
| 100% | +0.05 R | 73.7% (47.9–96.4) | 59.4% (35.6–84.8) |
| 100% | +0.10 R | 99.9% (99.1–100.0) | 97.0% (94.6–99.4) |
| 100% | +0.15 R | 100.0% (100.0–100.0) | 99.7% (99.2–100.0) |
| 100% | +0.20 R | 100.0% (100.0–100.0) | 100.0% (99.9–100.0) |

**Before the old ideas are re-scored:** about 850 worthless ideas would give about 6 screen passes
and 1 exam pass. Passes near those counts are therefore no evidence of an edge.
