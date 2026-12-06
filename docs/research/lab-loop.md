# Lab loop: the persistent research cycle

One cycle runs per day. An orchestrator agent (scheduled task) owns the cycle; up to five child
agents do the research. Each cycle must leave the system a better researcher than it found it.

## Cycle

1. **Orient.**
   - Read `algua lab report`, the latest `docs/research/lab-campaign-*/` lessons, and the open items
     in this file.
   - Weekly (Mondays), run `algua lab refresh` to append new market data.
2. **Choose the campaign by information value, not habit.**
   - Rank candidate areas by how much a result would change our beliefs per unit of cost.
     Under-explored families or datasets come first, then follow-ups that earlier lessons named,
     then data that would unlock new mechanisms. Repeats of rejected mechanisms are excluded.
   - Pick three to five areas, spread across at least two model providers (Claude and Codex).
3. **Extend the harness only when it is the bottleneck.** Examples: a new free dataset that unlocks
   many hypotheses, a missing execution mode, or a lab bug. Make the change in the orchestrator with
   tests; never in child agents.
4. **Fan out.**
   - Use one child per area, with the common brief (see `lab-campaign-1/README.md`) and about 10
     distinct hypotheses each.
   - Children write only hypothesis files and their campaign note, and never commit or judge.
5. **Validate survivors ruthlessly.**
   - A different provider reviews each survivor's code for look-ahead, data errors and leakage. It
     then independently reimplements the signal and must reproduce its train numbers.
   - Only a verified, unchanged survivor gets `algua lab judge`, which can run once per hypothesis.
6. **Record and learn.**
   - Commit the hypothesis files, campaign notes and harness changes to the research branch, and
     push it.
   - Update the scoreboard below. Synthesise cross-campaign lessons into the next cycle's
     priorities.
7. **Promote.**
   - A sealed-screen pass becomes a paper candidate. Paper observation is autonomous. If no execution
     path exists for that market, building one becomes the top engineering priority.
   - Real money always needs the owner's signed approval.

## Budget and limits

- At most one cycle per day and at most five child agents per cycle.
- Data must be free unless the purchase fits the approved data cap and is recorded.
- Escalate to the owner only for spending beyond approved limits, credentials, material financial
  exposure, irreversible external actions or real money.

## Scoreboard (update every cycle)

| Date | Cycle | Distinct hypotheses (cumulative) | Trials (cumulative) | Families × datasets covered | Survivors | Sealed passes | Paper candidates |
|---|---|---|---|---|---|---|---|
| 2026-12-06 | 1 | 55 | 230 | 14 families × 3 datasets (ETF daily 1995–2024, crypto daily and hourly 2020–2024) | 0 | — | 0 |

## Lessons so far (cycle 1, 55 hypotheses, 230 trials)

1. **The near misses form one cluster:** slow trades, paid by participants who must trade regardless
   of price, that trade rarely. Examples: month-end rebalancing, Halloween, the 2-day RSI oversold
   bounce, pre-FOMC drift, volatility-managed equity and crypto funding carry.
   - Each beats its placebo and is positive in validation.
   - Each alone has a Sharpe of 0.4–0.7, which cannot clear the deflated-Sharpe bar at about 230
     trials.
2. **Fast signals carry information but lose to costs.** PCA residuals, size lead-lag and crypto
   taker flow all beat their placebos before costs.
3. **Classic price-only premia are weak or dead** in diversified ETFs after 2000: cross-sectional
   momentum, betting against beta, 5-year reversal as value, and carry estimated from prices.
   Macro timing alpha was mostly the choice of asset, which the placebo exposed.
4. **Data, not ideas, limits carry, value and macro.** These need futures curves, FX forward points,
   point-in-time macro vintages and fundamentals.
5. **Agents caught six lab defects before they could mislead:**
   - train/validation bleed;
   - trial undercount;
   - sealed rows in memory;
   - daily crypto bar order;
   - same-bar VIX;
   - funding timestamp jitter.

   In addition, the stale 1990s prices that created a fake crypto liquidity edge are now blocked by
   a lab-wide liquidity floor.

## Next-cycle priorities (ranked by expected information per cost)

1. **Combine independent slow edges.** Write ONE preregistered hypothesis: an equal-risk portfolio
   of the cycle-1 mechanisms that beat their placebo on train. Fix the inclusion rule before running
   it.
   - Why: weak, uncorrelated edges combine (several Sharpe-0.5 streams at correlation near 0 can
     reach about 1).
   - The selection bias is real, so validation and the sealed screen are the guard.
2. **Next-open decision mode.** Gap fades and trades decided at the open cannot be expressed today.
3. **Free data that unlocks new mechanisms:**
   - Binance futures metrics (open interest, long/short ratios);
   - CFTC Commitments of Traders;
   - Kenneth French factors;
   - ALFRED macro vintages.
4. **Month-end reversal:** test rebalancing pressure reversing early the next month, a distinct
   prediction from the same mechanism.
5. **Low-turnover versions of the fast signals.** Use them as signals with banded rebalancing, not
   as new ideas.

## Open directions (maintained by the orchestrator)

- **Intraday futures through the lab.** Add an MES/gold minute dataset adapter so the earlier
  bespoke tests are reproducible and new intraday ideas cost one file each.
- **More free data.**
  - Kenneth French factors, for factor-neutral alpha.
  - CFTC Commitments of Traders, for positioning.
  - Treasury auction calendars, for event effects.
  - Crypto open interest and long/short ratios from the Binance data archive.
- **Survivorship-safe equities.** A point-in-time single-stock universe (the VPS mid-cap dataset)
  for cross-sectional anomalies.
- **Signal-duplicate screen.** Store each hypothesis's train return series and flag correlation
  above 0.8 with an earlier hypothesis.
