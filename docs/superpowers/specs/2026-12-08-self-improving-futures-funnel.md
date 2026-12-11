# Self-improving futures funnel

**Status: adopted 2026-12-08.** The owner gave Claude end-to-end responsibility for turning the
research funnel into strategies that can earn prop-firm payouts. This spec is the architecture and
the ordered backlog that both Claude sessions and the hourly supervisor work from. It extends the
[PRD](../../PRD.md) (§§9, 11, 13) and the [futures roadmap](../plans/2026-11-26-futures-roadmap.md)
(H4, E1, E2). It does not change live-money authority: going live, funded purchases and data
purchases stay with the owner.

## 1. The problem this solves

On 2026-12-08 the idea ledger held 454 scored ideas, 3,626 counted variants and zero candidates.
The best train t was 2.24 against a bar of 4.19. All 451 ideas with results failed the deletion
check. A strategy with a planted, uniform +0.13R edge per trade (253 train trades) scored train
t 2.35 and also failed both checks, so the screen rejects real edges of a size worth trading.
More ideas cannot fix that. The machinery has to be measured and corrected first, then kept
measured.

## 2. The funnel

| Stage | Where it lives | Moves on when |
|---|---|---|
| Source | `algua/futures/idea_sources.py`, `deploy/futures/sources.yaml` | the worker reads it |
| Idea | `algua/futures/ideas/<id>.py` (contract: [futures-ideas](../../research/futures-ideas.md)) | it passes lint, `idea-check` and the activity gate |
| Research screen | `algua/futures/idea_ledger.py` | it passes the current screen version on train and validation |
| Review | supervisor, different provider from the author | no look-ahead; independent reproduction matches |
| Holdout screen | blind judge (roadmap E1) | pass / fail / inconclusive under PRD §9.2 |
| Forward observation | observer on live prices (roadmap E2) | ≥100 forward trades with stability |
| Paper desk | IBKR paper (roadmap B5, Q3) | ≥10 clean sessions |
| Pilot and funded | owner-signed (PRD §§9.5, 11) | owner decision |

Every stage writes rows. Nothing moves a strategy by hand.

## 3. The loops

| Loop | Runs | Who | Job |
|---|---|---|---|
| Worker | continuously, ~20 min per cycle | Grok via OpenCode (`futures-idea-cycle.sh`) | read one source, write ideas, score them |
| Watchdog | every 10 min | systemd timer, no model | check liveness and freshness, restart stuck units, write `health.json` |
| Supervisor | hourly | Claude, T3 scheduled task bound to the owner's thread | read health and funnel metrics, fix the top bottleneck or advance the backlog, report |
| Owner | on demand | Lior | themes, sources, money, signatures |

The supervisor posts to the owner's thread. It stays silent, apart from a one-line status, unless
something changed: a fix landed, a candidate appeared, a stage advanced, or it needs the owner.

## 4. Design rules

1. **One harness per payoff shape.** Intraday futures strategies (the only shape prop firms allow)
   live in `algua/futures` and its idea ledger. Daily multi-day research stays in `algua/lab` for
   own capital. No third harness, and no copies of either.
2. **Everything is a row.** Every idea, variant, calibration run, gate version and holdout
   verdict is stored. The table is the count of everything tried.
3. **The screen is versioned code.** `SCREEN_VERSION` names the checks and thresholds. The ledger
   keeps raw measurements, so a new version re-screens history without rescoring, and every report
   names the version it used.
4. **The screen changes only from calibration.** A change needs a calibration run stored in the
   ledger and a dated note, committed before re-screening the real ideas. That note states the null
   false-pass rate and the power table, and it never looks at which real ideas would pass. The
   blind holdout and forward evidence are the error control. The research screen's job is to send
   them real edges, at a known false-pass rate.
5. **The simulator and context are versioned too.** A new exit type or input is a new version and
   makes new rows. It never relabels old ones.
6. **No scratch analysis.** An analysis needed twice becomes a CLI command with tests. One-off
   read-only queries are allowed but never left behind on a host. All code lands by PR to `main`,
   and the VPS deploys only CI-green `main`.
7. **One work lane.** Pushes go to `roadmap/futures-20261126` (the only branch the NixKit gate
   accepts with `--no-verify`), so at most one change is in flight. The supervisor starts backlog
   work only when that branch equals `main` and no PR from it is open. Otherwise it monitors only,
   and merges the open PR if CI is green and the PR is its own.
8. **Blindness.** The worker never sees holdout results. The supervisor sees only the aggregate
   holdout pass rate (the PRD leak monitor). Passers flow to observation automatically.

## 5. Components

### 5.1 Screen calibration (`algua futures screen-calibrate`)
- Planted-edge oracle rules run through the unchanged `evaluate_search`. Each rule trades a fixed
  share f of sessions at a seeded random minute. It picks the side whose bracket wins with
  probability q: it reads the future on purpose. q = 0.5 is the null.
- The grid covers f ∈ {0.08, 0.3, 1.0} (≈250, 1,000 and 3,300 train trades) and q from null up to
  about +0.20R per trade.
- Each cell reports the realized R per trade and the pass rate of every check and of the whole
  screen.
- Stored in a `calibrations` ledger table with the screen version, simulator version and seeds.
- The null rows give the per-idea false-pass rate. The others give power.

### 5.2 Screen v2
Chosen from calibration only (rule 4).
- **Acceptance target:** per-idea null false-pass rate ≤ 1%, with its one-sided 95% upper bound
  ≤ 2%. Power at +0.10R per trade is reported for every frequency.
- **Known fix:** deletion removes the best 5% of *active* sessions. The all-session version cuts
  most of a sparse strategy's winners. That rejects sparse strategies for being sparse, not for
  depending on a few days, which is the property §9.6 is after.
- **Count tracked by the supervisor:** expected false candidates per month = null rate × ideas
  scored per month.

### 5.3 Funnel metrics (`algua futures funnel-status`)
One JSON read for the supervisor and the dashboard:
- **Loop throughput:** cycles, ideas, idle, import failures and scoring errors over the last 24 h.
- **Screen:** its version, candidates, best t, and power at +0.10R from the latest calibration.
- **Sources:** yield per source kind.
- **Downstream:** holdout pass rate (aggregate) and observation progress.

### 5.4 Watchdog (`algua-futures-watchdog.timer`, 10 min)
- **Red when:** the worker has not finished a cycle within 60 min (excluding a recorded quota
  back-off), a unit failed, the deploy lags CI-green `main` by more than 30 min, the source queue is
  empty, or the disk is short.
- **Restarts** a worker cycle stuck past its timeout.
- **Writes** `loop/health.json`.
- **Never** edits code or data.

### 5.5 Prop-rule replay
- A firm rulebook is data (FundedNext 50K Rapid first, then FTMO), replayed over a candidate's daily
  P&L at a chosen contract size.
- Reports pass probability, expected payout and drawdown breach risk, so the funnel optimises
  payouts (PRD §11).

### 5.6 Holdout judge (roadmap E1, research-screen scope)
- A separate system user that alone reads sealed sessions. It takes submissions from a one-way
  mailbox and applies the PRD §9.2 bar:
  - net profit at 5% one-sided with session-block resampling;
  - beats random entries;
  - deletion survival;
  - too few trades means inconclusive.
- Writes verdicts to the trading side. Exact package duplicates are idempotent.
- Built to the roadmap's E1 isolation requirements.

### 5.7 Harness v2
- **Context:** same-minute bars of the owned markets (ZN, CL, 6E, GC and the rest) and earlier
  sessions' minute bars.
- **Exits:** trailing and break-even stops and other timed exits (a new simulator version).
- Each addition is driven by what the cycle notes most often say they could not express.

### 5.8 Ideation feedback
- Mechanical lessons from the ledger reach the worker prompt each cycle: yield by family, focus and
  source, and the common failure checks.
- After ~10 pulls per arm: Thompson-sampling allocation over focus lenses and source kinds, using
  research-window rewards only (PRD §13).

## 6. Backlog (in order; tick when merged and deployed)

- [x] B1. This spec; the hourly supervisor replaced the daily orchestrator (2026-12-08).
- [x] B2. Screen calibration (5.1) with tests. The preregistered grid started on the VPS at
  2026-12-08 13:32 UTC as transient units, one after the other to protect memory (2 cores, 8 GB):
  - `algua-screen-calibration-a` covers f = 1.0 and takes about 8 hours;
  - `algua-screen-calibration-b2` waits for it, then covers f = 0.08 and 0.3 (about 4 hours).

  It is done when both are inactive and `calibrations` holds 2,250 rows (750 per f). Runs already
  stored are skipped, so after a crash rerun the same commands from the
  [preregistration](../../research/2026-12-08-screen-v2-preregistration.md).
- [x] B3. Screen v2 (5.2). The preregistration is committed. When both calibration units have
  finished (2,250 rows):
  1. Run `algua futures screen-choose-t` on the VPS (user algua, the deployed checkout).
  2. Record its result in the preregistration's Result section: T\*, the boundary nulls with their
     upper bounds, and the power table.
  3. If T\* exists, set `V2_T_MIN` and `CURRENT = "v2"` in `algua/futures/screen.py`, all in one
     PR.
  4. After the deploy, read `algua futures idea-report` and send every v2 candidate through review
     (supervisor runbook, step 2.3).
  5. If no T\* exists, record that and keep v1.
  - 2026-12-09: no T\* exists. The f = 0.08 and 0.3 boundary nulls fell at q = 0.575, which has
    only 30 runs. With 30 runs no T can meet the 2% bound. Amendment 1 of the preregistration
    tops those cells up to 150 runs; then rerun steps 1–5.
  - 2026-12-09 11:25 UTC: Result 2 gives T\* = 2.8 (all three boundary nulls 0/150 at T\*).
    Steps 1–3 land together; step 4 (review of v2 candidates after the deploy) remains, then tick.
  - 2026-12-09 13:20 UTC: v2 deployed (`fbb4263d`). `idea-report` screens 698 ideas: 0 candidates,
    696 rejected, 2 scoring errors. Best train t is 2.24, and the top six fail only the t bar.
    Nothing to review; B3 done.
- [x] B4. `funnel-status` (5.3) and the watchdog (5.4), deployed 2026-12-08.
- [x] B5. Prop-rule replay (5.5): FundedNext 50K Rapid Daily; FTMO waits for a confirmed 50K mapping.
- [x] B6. Holdout judge (5.6): `algua-judge` user, private sealed store and cross-market cache,
  timer every 15 min, deployed 2026-12-08. Still missing: E2 observation of passers (B10).
- [x] B7. Harness v2 context (5.7): same-minute cross-market paths (`ctx.markets`) and the
  earlier 60 sessions' minute bars (`ctx.sessions`, 2026-12-08).
- [x] B8. Harness v2 exits (5.7). Ordered by how often the committed cycle notes name the
  missing exit (2026-12-08: a timed exit or N-minute hold in 9 of 36 notes, trailing and
  break-even stops in 2 each).
  - [x] B8a. Per-candidate time exit (`Candidate.exit_index`, simulator
    `mes-minute-time-exit-v1`); fixed-bracket episodes are unchanged.
  - [x] B8b. Trailing and break-even stops (`Candidate.trail` / `breakeven`, simulator
    `mes-minute-managed-stop-v1`); other episodes are unchanged.
- [x] B9a. Bounded ledger lessons in the worker prompt (`algua/futures/lessons.py`). It gives
  yield by family and source kind, the most-failed checks and the top 25 ideas, and points at the
  idea files for dedup instead of listing them.
- [ ] B9b. Thompson-sampling allocation over focus lenses and source kinds after ~10 pulls each
  (5.8).
- [ ] B10. Forward observer (E2) once live prices arrive with the IBKR account.

The supervisor may reorder when a measured bottleneck says so, and records why in this list.

- [ ] B11. Volatility-sized measurement, screen v3 and judge v2 (owner-approved 2026-12-10): slices in
  the [design](2026-12-10-volatility-sized-measurement.md). The idea worker resumed
  2026-12-11; the hourly supervisor stays paused by the owner. Adopted 2026-12-11: it supersedes §5.1, §5.2's checks and §5.6's bar, and
  the v1/v2 screen code is removed.

Steering notes (supervisor, every ~6 hours):
- 2026-12-09 01:30 UTC. Focus rotation re-ranked from family yields (620 ideas, screen v1):
  event and calendar lead with two slots each; flow and order-flow lenses move back. Source
  kinds are not compared yet (video 3 and x 4 pulls, below ~10). B9b waits for screen v2: under
  v1 no arm has a single pass, so a pass-based reward cannot separate arms.
- 2026-12-09 13:30 UTC. Re-ranked under screen v2 (698 ideas, 0 passes). Near misses (train
  t ≥ 2, failing only the t bar) come from seasonality (2 of 71), breakout (1/61), momentum (1/78)
  and flow (2/246); event (0/82), volatility (0/80) and reversion (0/77) have none. Calendar keeps
  two slots, event drops to one, trend and breakout lenses move up, and volatility-regime moves to
  the back. Source kinds: paper 43 pulls (14 ideas), video 7 (6), x 5 (2); video and x are still
  below ~10 pulls. B9b still waits: no arm has a v2 pass.
