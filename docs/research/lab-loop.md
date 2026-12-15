# Lab loop: the persistent research cycle

> **Paused 2026-12-07.** The owner asked that research use the existing harness instead of a
> parallel one. The continuous loop now feeds the futures desk funnel through the H4 harness: see
> [futures-ideas.md](futures-ideas.md). The lab code, data and ledger are kept as a record. Its one
> sealed test (`port_slow_independent`) failed.

The lab runs **continuously on the VPS** through the existing agent harness. A daily review on the
operator's Mac verifies, judges and steers it.

## Continuous cycle (VPS, `algua-lab.timer`)

- **Where it runs.** The units are `algua-lab.service` and `algua-lab.timer`, under user `algua`, in
  the checkout `/home/algua/Projects/algua-lab`, which is on its local branch `lab/vps`.
- **Data.** The lake and ledger live in `/home/algua/algua-data/lab`.
- **Cadence.** The next cycle starts 5 minutes after the previous one ends. A provider quota error
  pauses the loop for 60 minutes. There is no daily cap: the deflated-Sharpe bar rises with every
  counted trial, so volume cannot buy a survivor.
- **What one cycle does** (driver: `.opencode/scripts/lab-cycle.sh`):
  1. Merges harness updates from `origin/roadmap/futures-20261126` and runs `uv sync`.
  2. Runs the lab agent (`run_agent.sh --mode lab`, OpenCode, model from `opencode.json`) in a
     throwaway worktree. The bwrap write wall is on, the sealed store is masked, and there are no
     web tools. The agent writes about six new hypothesis files plus a note, steered by a rotating
     focus (12 lenses) and the ledger summary. It never computes performance itself.
  3. The trusted driver imports only new, well-formed, lint-clean files.
  4. The driver scores them with `algua lab run` in a jail with no network, a read-only host and
     the sealed store masked.
  5. The driver writes `docs/research/lab-cycles/<stamp>.md`, updates `loop/cycles.jsonl` and
     `loop/survivors.json`, and commits locally.
- **One ledger.** `/home/algua/algua-data/lab/ledger.db` on the VPS is the lab's record of what it
  scored. Every cycle scores every new or changed hypothesis file, including ones merged from
  upstream, so a manual campaign is pushed to the research branch and the VPS scores it. The bar
  uses the single trial count across all systems (`algua/trials`, since 2026-12-15), which also
  holds the Mac ledger's variants.
- **What it never does.** It never runs `algua lab judge` and never pushes. The VPS has no GitHub
  credentials.

## Daily review (operator Mac, scheduled task)

1. Fetch the VPS lab branch, review the new cycle notes, merge them into the research branch and
   push.
2. For every flagged survivor, a different provider reviews the code for look-ahead and leakage,
   then independently reimplements it and must reproduce its train numbers. Only then run
   `algua lab judge` (once, on the VPS), with
   `ALGUA_FUTURES_IDEA_DIR=/home/algua/algua-data/futures-ideas` set and
   `algua trials count --require futures_ideas --require lab` passing first, so the bar counts
   every trial. A new survivor's own variants make it `ledger_stale` at first: copy the listed
   `lab_unrecorded` ids into `algua/trials/lab_variants.txt` with a new lab row, merge, and wait
   for the VPS checkout to update before judging.
3. Improve the harness when it is the bottleneck (data, modes, lab bugs), with tests, then push.
   The VPS picks the change up on its next cycle.
4. Update the scoreboard and priorities below. Re-rank the focus list in `lab-cycle.sh` when the
   lessons change.

## Earlier manual campaign procedure (still valid for large fan-outs)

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

- The VPS loop is continuous, within the operator's existing OpenCode subscription. Manual fan-out
  campaigns run at most once per day, with at most five child agents.
- Data must be free unless the purchase fits the approved data cap and is recorded.
- Escalate to the owner only for spending beyond approved limits, credentials, material financial
  exposure, irreversible external actions or real money.

## Scoreboard (update every cycle)

| Date | Cycle | Distinct hypotheses (cumulative) | Trials (cumulative) | Families × datasets covered | Survivors | Sealed passes | Paper candidates |
|---|---|---|---|---|---|---|---|
| 2026-12-06 | 1 | 55 | 230 | 14 families × 3 datasets (ETF daily 1995–2024, crypto daily and hourly 2020–2024) | 0 | — | 0 |
| 2026-12-07 | VPS cycle 1 | 61 | 268 | +6 (combination, flow, crypto crowding, credit, rates, event) | 1 (`port_slow_independent`) | 0 of 1 (fail) | 0 |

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

## First sealed test (2026-12-07)

`port_slow_independent` was the first continuous-loop survivor: an equal-risk combination of
Halloween, month-end rebalancing and RSI(2).
- **In-sample result:** train Sharpe 0.88, alpha t 3.55, validation 2.04, placebo p 0.01, deflated
  Sharpe 0.957 at 268 trials.
- **Independent check:** a Claude reimplementation reproduced every number and found no look-ahead.
- **Sealed screen:** fail.

Lessons:
- **Selecting sleeves by their validation sign makes validation in-sample.** A combination's
  validation Sharpe is not evidence. Only the sealed screen is.
- **Diversity was overstated.** Two of the three sleeves are long US-equity timing, correlated 0.81
  when both are invested. The latest train block (2018–22) already showed no alpha.
- **The execution assumption flatters the result.** Filling at the signal's own close helps
  month-end the most: train Sharpe falls from 0.88 to 0.76 with a one-day delay. The next-open
  decision mode stays a priority.
- **Harness fixes:**
  - The code hash now covers imported sleeves.
  - A judged hypothesis never re-enters the survivor list.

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
