# Algua architecture — implementation map

Algua looks for profitable, robust strategies in any market and any holding period. This page says
what each package owns, how an idea travels from a file to a verdict, and where each rule in
`AGENTS.md` is enforced. The frozen US-stock platform (registry, paper/live lanes, operator, fleet,
dashboard, leap/forage ideation) was deleted on 2026-12-14; the git history keeps it.

## Packages

| Package | Owns |
| --- | --- |
| `algua/markets` | The shared data layer (being built): contract specs, research windows and the sealed start in one place (`specs.py`); one reader for every owned Databento minute folder that refuses the sealed years and fingerprints the files it read (`minutes.py`); front-contract, price-at-time and daily-close views that keep the actual contract (`views.py`); the CME quarterly roll calendar and the stitched S&P history, ES before 2019-05-06 then MES (`rolls.py`); daily front-contract sessions and the multi-market daily panel (`daily.py`). |
| `algua/scoring` | The shared scorer. `score.py`: t over every session, costs on, double-cost, best-days-removed, halves, by-year, random-direction share and the screen verdict. `checks.py`: Sharpe, Newey–West alpha, deflated Sharpe, the circular-shift placebo, nearby settings, the look-ahead check and the lab's eight-check gate (the lab now calls these). `weights.py`: daily portfolio weights to returns with bps costs and roll round trips. Pure arithmetic. |
| `algua/trials` | The single trial ledger: `ledger.csv` (snapshots of the machine ledgers and one row per hand-run study) and `lab_variants.txt` (the union of the two lab ledgers). `ledger.count` is the one trial count; the lab's deflated Sharpe uses it. Reads files only. |
| `algua/studies` | Studies on the shared layer. `reproduce.py` lists the recorded numbers of past tests and `algua study reproduce` checks the shared layer still gives them. |
| `algua/funnel` | The one funnel ([design](superpowers/specs/2026-12-15-one-funnel-design.md)), being built. `panel.py`: the funnel's nine markets (`markets/specs.TRADED`; NQ since 2026-12-19) on one 17:00-15:00 Chicago minute grid, memory-mapped. The fake-idea runs and the link search keep the eight they were calibrated on (`specs.CALIBRATED`). `engine.py`: one trade's fills and costs in any market, entering with a limit, market or stop order (the paper desk places limits only, so a screen records whether the desk can place an idea's entries). `score.py`: what a rule sees, its daily R per market, the random-entry control and the look-ahead check. `attacks.py`: the screen's coin-flip and late-entry replays of an idea's own trades. `fixes.py`: the fixed menu of fixes; [none may be used now](research/2026-12-16-funnel-fake-ideas-result.md). `steps.py`: the first test, the fix decision, the screen and the loss report. `flow.py` and `ledger.py`: one idea through those steps, in order, with its frozen code and every setting scored on record. `fakes.py`: worthless ideas through the same steps; `exam_bar.py`: the same ideas set the exam's bar. `exam.py`: the blind judge, on the same code; `mailbox.py`: what a submission must hold. `tag.py`: an idea from the `reading` theme or an owner row (unless its `from` says `blind`) is tagged, built from outside material; the ledger keeps the theme and tag from the first test, and a later sheet edit changes nothing. `forward.py`: a tagged idea's forward exam instead of the sealed one ([spec](superpowers/specs/2026-12-19-survey-and-ideation-design.md), option A). `eda.py`, `eda_svg.py`, `eda_page.py` and `eda_run.py`: `algua funnel eda`, one self-contained page per idea and per batch on the training years only, from the ledger and the frozen code run in the jail (pages drawn outside it); they decide nothing and stay in the data folder (skill: `.agents/skills/funnel-eda`). |
| `algua/futures` | Futures research and the attended paper desk experiment: contract conventions (`market.py`), price loading with the sealed cutoff (`prices.py`; `continuation_real.py` for the old idea engine), the minute simulator and equal-risk scorer (`vol_search.py`, `screen_v3.py`), the idea ledger (`idea_ledger.py`), what an idea file reads and returns (`intraday_search.py`, `intraday_ideas.py`), the cross-market cache (`cross_market.py`), prop-firm replay (`prop_replay.py`) and the offline/IBKR-paper desk modules (`offline_desk.py`, `journal.py`, `ibkr_*.py`). |
| `algua/futures/ideas` | One file per intraday idea, written by the research worker. |
| `algua/lab` | The cross-asset lab: a free data lake (ETFs, crypto perpetuals, FRED macro, daily futures from the shared reader), the scorer with controls and the deflated Sharpe (`evaluate.py`), and the lab's own trial ledger (`runner.py`), whose verdicts use the single count in `algua/trials`. |
| `algua/lab/hypotheses` | One file per lab hypothesis. |
| `algua/data` | Immutable, content-hashed snapshots (`store/`, `manifest.py`, `verify.py`), the bar schema (`schema.py`) and the Databento MES/ES-proxy importers (`mes_history.py`, `es_proxy_history.py`). |
| `algua/provenance` | Snapshot identity and the dependency hash. |
| `algua/primitives` | Atomic writes, file locks, bounded reads and SSH-signature verification. |
| `algua/observability` | Structured logs and the alert hook. |
| `algua/calendar`, `algua/config`, `algua/contracts` | Exchange calendars, settings, and pure shared types. |
| `algua/cli` | The `algua` command: `version`, `doctor`, `data`, `funnel`, `futures`, `lab`, `study`, `trials`. |

## How an idea becomes a verdict

1. **Write.** The research worker (`.opencode/scripts/futures-idea-cycle.sh`, through the single
   agent seam `run_agent.sh`) adds new files to `algua/futures/ideas/`. It cannot see licensed
   data or the ledger, has no web tools, and writes only inside its worktree.
2. **Check.** The trusted driver accepts only new, lint-clean files that pass
   `algua futures idea-check` on invented sessions.
3. **Score.** `algua futures idea-run` scores each file on train and validation only, in equal-risk
   units with costs, at most nine settings and a random-time control. Every score is a row in the
   ledger, which never forgets a trial.
4. **Screen.** `algua futures idea-report` applies screen v3's calibrated t bar.
5. **Exam.** A reviewed candidate is queued in the judge's mailbox (`algua/funnel/exam.submit`). The judge, a
   separate user with no network, scores it once on the sealed years, judged on their own under the
   named rule in `algua/funnel/exam.RULE` (`algua/scoring/exam.RULES`; every verdict records its
   rule). A tagged idea (`funnel/tag.py`) never takes the sealed exam: its submission carries the
   ledger's freeze time, and the judge scores only the sessions that open after it, under
   `forward-t1.65` (`funnel/forward.py`). It is judged once, at the first run with 30 traded
   forward sessions, waits until then, and is retired as inconclusive with fewer a year on. The
   judge's panel runs through `forward.OWNED`, which each monthly data top-up moves on; the sealed
   exam still reads only `exam.SEALED` to `exam.END`. Everyone else sees only aggregate counts
   (`algua funnel exam-summary`, with forward passes next to the 5% luck would give).

The lab follows the same shape with `algua lab run` (score every unseen variant), `report` and
`judge`.

## Where the rules are enforced

| Rule (`AGENTS.md`) | Enforcement |
| --- | --- |
| 1 No look-ahead | `prices.read_decision_bars` cuts at the last closed minute; `data/serve.py` serves a half-open `[start, end)` window; the simulators fill on the next bar. |
| 2 Fingerprinted data | `data/store` publishes snapshots atomically under a content hash; `algua data verify` reads every payload back. `markets/minutes.read` hashes every raw file it reads and studies record the fingerprint. |
| 3 Sealed exam | `markets/minutes.read` refuses a cutoff after `markets/specs.SEALED` and never opens a later file; `continuation_real.load_sessions` and `lab/data.py` stop at the sealed start; only the `algua-judge` user can build the panel `funnel/exam.py` examines. |
| 4 Every attempt counts | The funnel's ledger (`funnel/ledger.py`), the futures ledger (`idea_ledger.py`) and the lab ledger (`runner.py`) record every variant; `trials/ledger.py` counts them with every hand-run study, and `algua trials count` fails when a machine ledger is ahead of the file: after a batch of ideas, add a `snapshot` row for its ledger. |
| 5 Identity | Ledger rows key on the idea file's content hash and settings. |
| 7 Honesty checks | `scoring/score.summary` reports net t, gross t, double-cost t, best-days-removed t and the halves for every shared-layer result; `scoring/checks.py` holds the placebo, deflated Sharpe, alpha, plateau and look-ahead checks, used by both the lab and `algua/studies`. |
| 8 Owner signature | `primitives/ssh_signature.py`; `approvers/allowed_signers` is the trust anchor. |
| 12 Agents only supply ideas | `run_agent.sh --mode funnel` (no tools, bwrap, refuses a fallback agent); `funnel/jail.py` runs idea code without network, sign-ins or price files; `funnel/ledger.py` freezes the code at its first test. |
| Layering | `lint-imports` contracts in `pyproject.toml`. |

Rules 6, 9, 10, 11 and 13 are design rules for the shared scorer and the
desk that are not yet built (see "Next" below).

## Operations

The research VPS runs the units in `deploy/systemd/vps-managed-units`: `algua-deploy.timer`
(fast-forwards to CI-green `main`), `algua-funnel.timer` (one batch of ideas, then nothing until the
batch in the unit file grows), `algua-futures-ideas.timer` (the old idea loop, off),
`algua-futures-watchdog.timer` and `algua-futures-judge.timer`. See `deploy/systemd/README.md`.

## Adding things

- **A futures idea:** a new file in `algua/futures/ideas/` (contract:
  `docs/research/futures-ideas.md`).
- **A lab hypothesis:** a new file in `algua/lab/hypotheses/` with `META` and `weights()`.
- **A CLI command:** a function in the matching `algua/cli/*_cmd.py`; new command modules are
  mounted in `algua/cli/main.py`, and command modules never import each other.

## Next

The owner agreed (2026-12-14) to replace the separate scorers (lab, screen v3, one-off faithful
scripts) with one data layer and one scorer for any market and holding period. It must reproduce
the results already recorded in `docs/research/` before anything new is tested on it.

Progress (2026-12-14): `algua/markets`, `algua/scoring` and `algua/studies` exist, and
`uv run algua study reproduce --raw-dir <root>` reruns the past tests on them. Every recorded number
checked reproduces exactly (133 numbers and a panel hash): the intraday momentum table (8 markets
and the portfolio), the ZN auction cycle, the release-day premium in MES, the opening-range breakout
in MES and NQ, and the daily panel the trend test was scored on (bit-identical); see
`docs/research/2026-12-14-shared-layer-reproduction.md`. Since 2026-12-15 the lab's checks live in
`algua/scoring/checks.py` and the trend test itself reproduces on the shared scorer (64 more
numbers, 197 in all, plus 6 new trend train numbers). One trial ledger now counts every
system (`algua/trials`; 15,381 trials). The one-off tests and loaders the shared layer replaced were
deleted on 2026-12-15 (`docs/research/2026-12-14-shared-layer-reproduction.md`, "Old code retired").

The funnel's engine (2026-12-16) trades the funnel's markets (nine since 2026-12-19) over the
funded trading day and the judge runs on it. It plays every trade of the old ideas exactly as the old engine did
(`docs/research/2026-12-16-funnel-engine-parity.md`). Since funnel-2 (2026-12-18) a rule also sees
today's scheduled releases and the sessions left in the month, both from schedules published in
advance (`funnel/dates.py`); the desk does not run funnel rules yet, and when it does it must hand
them the same `Day` (rule 10). Each test and screen also prints the smallest detectable R per trade,
win rate, payoff, worst day, drawdown and longest losing streak (`funnel/shape.py`). Since funnel-3
(2026-12-19) the owner's 2R rule is enforced: a card's target is at least twice its stop
(`funnel/card.py`), one trade with a target under twice its stop stops the idea (`score.py`,
`UnderTwoR`; fixes and nearby settings never go under it), and the screen fails an idea whose
average win is under twice its average loss after costs (`payoff_at_least_2r`). An idea that exits
with a trailing stop sets a far target, and that measured payoff is what makes it 2R (owner,
2026-12-19). Since funnel-4
(2026-12-19) the screen also attacks an idea that reaches the bar with four checks that can only
fail it (`funnel/attacks.py`, `steps.screen`): its own trades with a fair coin for each side, 1,000
draws from a fixed seed, must not reach its training net R at their 95th percentile
(`beats_coin_flip_direction`, the random-direction control of rule 7); the same trades decided a
minute later must still make money (`late_entry_profit`; +5 and +15 minutes are shown, never
decide); it must make money at double costs (`double_cost_profit`); and its average cost per filled
trade must be at most 0.1R (`cost_per_trade_under_0_1r`). The first-test and screen random-timing
control (one partner session, same side) stays. Since funnel-5 (2026-12-19, owner decision) an
idea that passes the screen but does not make money in the year after training (2023-11-26 to
2024-11-26, `steps.VALIDATION`) is refused at submit and never reaches the exam; that year's net R
stays in the ledger and never in a step's answer. The old idea engine (`continuation_real.py`,
`overnight_context.py`, `cross_market.py`, `idea_ledger.py`) stays as a record and reference until
the funnel's own idea loop replaces it.
