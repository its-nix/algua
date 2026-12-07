# Algua — Agent Operating Guide

Algua is being built into a mostly autonomous quantitative trading company. You (an agent) and the human operator
drive the system through the **same** CLI. Every data command emits JSON on stdout.

## Orientation — where to look
Document roles: the PRD governs product intent; this guide, `AGENTS.md` and the operating
playbook govern present permissions; architecture records evidenced implementation status.
Dated assessments preserve history. An approved target requires reviewed implementation before
it changes runtime controls or permissions.

- **THE VISION OF RECORD:** `docs/PRD.md` — what Algua is for, how success is measured, the
  economic thesis, capital constraints, human authority and futures build sequence (§§17–18).
  It governs product direction. A conflict with current controls is work to reconcile through
  their review process, never authorization to bypass them.
- **START HERE if you are adding anything:** `docs/architecture.md` — the one-page module map: what
  each package owns, and the registration seam for adding a provider / importer / broker / tracker /
  calendar / strategy / command — new module + one registration line, not a core-file rewrite.
  It also lists the walls (PIT,
  single-use holdout, the paper→live gate, lane parity, research diff restrictions) so you know why a
  change might be refused.
- **Dated September gaps and issue migration:** `docs/vision-reconciliation.md`; use architecture
  and current source/tests for implementation status.
- **Historical architecture rationale:** `docs/superpowers/specs/2026-05-29-algua-platform-architecture-design.md`.
  Dated plans preserve earlier decisions; the current roadmap is PRD §§17–18.
- **Why the rules exist (detail):** `docs/agent/operating.md`
- **Delivering changes:** `docs/agent/story-delivery.md` — small runnable slices, focused checks
  and a bounded review proportional to the change. No planning framework or Todoist mirror is required.
- **Current priorities (2026-11-26):** follow PRD §24. Specify evidence statistics, verify Stage 0
  and build toward a one-slot MES paper desk. The commands below describe the frozen stock lane.
  Todoist is the shared execution board for agents and Lior; GitHub holds code/review/evidence.
  Preserve claims, link milestones to their execution cards, and distinguish implementation,
  installation, operational acceptance and trading qualification. This changes no permissions.
- **How this foundation was built (task plan):** `docs/superpowers/plans/2026-05-29-foundation-command-surface.md`
- **Reviewing/fixing the system?** Read `AGENTS.md` first (review mandate + invariants + deferred scope).
- **Data contract:** `docs/contracts/bar-schema.md` — the shape of bars crossing the
  data↔research seam.
- **Current state:** data, research/backtesting, paper/live execution, portfolio/risk,
  knowledge/tracking and operator machinery are implemented. The architecture map describes
  these packages and distinguishes partial capabilities from targets.

## Knowledgebase and Drive assets

**Research knowledge lives in the SQLite registry**, the one authority: retrieve it with
`research knowledge search`/`brief` before starting research (see the command surface). The
[Algua KB](algua-kb/README.md) holds reviewed documents (principles, operations records) and an
optional Obsidian export; nothing in research, gating or trading reads it. [Its Drive asset bridge](algua-kb/drive-assets.md) links the access-controlled commercial-assets folder and the canonical private [Nix company KB](https://github.com/its-nix/knowledgebase/blob/main/START-HERE.md). This repository is public: do not publish private Drive file links, credentials, trade or account records, or other restricted data. Do not duplicate notes in Drive or treat any document or company summary as permission to bypass runtime/trading gates.

## Golden rules
- Drive the system through `uv run algua ...`. Never reach into modules to bypass the CLI.
- You may operate the lifecycle autonomously **up to and including `forward_tested`**.
- You may **never** put a strategy live. The `forward_tested -> live` transition requires a
  verified human approval AND a fresh forward-test certificate; the system enforces this.
- Research workers follow their narrower `candidate` ceiling. Research merge-backs stay inside
  the existing diff allowlist; broader repair/deployment autonomy requires explicitly reviewed
  implementation. PRD adoption does not change gates, capital, runtime settings or permissions.
- Keep `algua/contracts` and `algua/features` pure (no I/O, no cross-module imports
  beyond contracts). Import-linter enforces boundaries; run `uv run lint-imports`.

## Command surface
- `uv run algua version` — version JSON.
- `uv run algua doctor` — environment readiness; non-zero exit means a failed check.
- `uv run algua fleet status` — fleet-wide health rollup: every strategy's stage, kill-switch/
  global-halt, drawdown, last tick, and a fail-closed tick-staleness/health verdict in ONE read,
  worst-offender-first. Pure read (no broker call); always exits 0.
- `uv run algua fleet health` — loop-liveness / heartbeat GATE for an external watchdog (systemd
  `OnFailure=`, cron, k8s liveness): same rollup as `fleet status` but EXITS NON-ZERO iff an
  operator loop is dead/stalled/drifted/never-started (an operational strategy —
  live/paper/forward_tested — that is `stale`/`drift`/`idle`/`halted`), the account is globally
  halted, or a fleet row is corrupt. Cadence is COMPLETED sessions of the CONFIGURED exchange
  (`ALGUA_EXCHANGE`, default XNYS) since the last tick (never
  wall-clock), so a weekend/holiday gap never false-alarms; a benched/retired strategy's ancient
  tick never wedges it red.
- `uv run algua paper run-all --refresh` / `uv run algua live run-all --refresh` — the always-on
  lane cycle resolves-or-ingests its OWN bars each session (#556): union of every tickable
  strategy's gate-bound universe ∪ ledger-held ∪ broker-held symbols over the cycle window; each
  symbol's newest bar must fall on the session the tick decides on (`previous_session(today)`)
  and each universe symbol must carry its strategies' history floor; a same-request snapshot is
  reused only if it still passes that wall (content hash re-checked). Missing/stale/misdated/
  short → `refresh_failed`, nothing minted, no tick, the timer retries; every tenant failing to
  plan → `cycle_plan_failed`. `--snapshot <id>` is the explicit replay path (exactly one of the
  two; `--end` is derived under `--refresh`). Tick rows record the `snapshot_id` they decided on
  (v45) and the operator marks a session complete only with one; `fleet status` reports
  `decision_stale_sessions` (vs now) and flags `stale` past 2 (`DECISION_STALE_AFTER_SESSIONS`).
  `uv run algua data refresh-bars --symbols … --start D --end D --require-bar-on D [--min-rows N]`
  is the manual primitive.
- `uv run algua registry add <name>` — register a strategy (stage `idea`).
- `uv run algua registry list [--stage S]` — list strategies.
- `uv run algua registry show <name>` — strategy + transition history.
- `uv run algua registry transition <name> --to S --actor agent --reason "..."` — advance stage.
  A paper-lane exit (`paper -> candidate|dormant|retired`, `forward_tested -> retired|live`)
  drains the strategy's own resting paper orders first, so it needs the paper credentials and a
  reachable paper venue, and takes `operator.lock`: run it from the operator's checkout (the main
  checkout) so it excludes the paper timer. A refusal right after cancellation, or for a fill the
  venue has not published yet, clears on retry.
- `uv run algua paper promote <name>` — gate `paper -> forward_tested` on ≥63 broker-clocked
  daily return observations (≥90% session coverage), realized Sharpe ≥ max(0.5×holdout, 0.3),
  vol/drawdown bounds, clean integrity + account hygiene, evidence ≤5 sessions stale; the
  threshold flags (`--degradation-factor`, `--sharpe-floor`, `--min-observations`,
  `--min-coverage`, `--min-vol`, `--max-drawdown`, `--max-staleness`,
  `--forward-sharpe-confidence`) are tighten-only for EVERY actor — loosening one is refused. A
  passing run is the ONLY path to `forward_tested`; re-running at `forward_tested` refreshes the live-wall
  certificate without changing the stage.
- `uv run algua paper handoff NAME` — unallocate and drain qualified frozen paper exposure;
  no new tick, kill switch or live authority. `live activate-experimental NAME --capital USD`
  previews the approved historical-plus-five-session route; `--actor human` only issues its
  challenge. Only the enrolled human's exact signature activates/allocates the frozen deployment.
  See [capped live](docs/agent/capped-live.md); raw frozen registry go-live stays refused and no
  strict forward certificate is manufactured. Capital increases require a new signed request.
- `uv run algua paper merge-back --branch B --strategy S --universe U --start D --end D` —
  current source admits an **already merged, exact-head verified PR** through the reviewed-PR
  admission seam; it does not publish merges/reverts to `main`. Missing review/check/tree/isolation
  evidence remains pending. The admission/recovery implementation is marked DRAFT and is not an
  activated production policy. Optional draft-PR publication is separate and default-off. The
  retained promotion/intake saga still uses identity-bound journals and gate evidence; historical
  direct-main/revert descriptions are not current operating instructions. Review the installed
  revision and [admission prerequisites](deploy/systemd/README.md#draft-verified-pr-admission-not-activated)
  before use. Coordinate with paper ticks through the existing operator lock; no merge, release
  or protected-file permission is granted here.
- **Go-live is the only signed approval.** The gates are fixed at the same values for every actor:
  `--actor human` on `research promote` / `paper promote` is an audit label that unlocks nothing.
  There is no signed override and no relaxation flag (`--actor-signature`, `--n-combos`,
  `--allow-non-pit`, `--allow-holdout-reuse`, `--assume-terminal-last-close` and `--new-family`
  were removed with #329's human-actor path). An exception needs a reviewed code change, not a
  signature. `registry enroll-approver` enrolls go-live keys only; the anchor is
  `approvers/allowed_signers`.
- `uv run algua registry transition <name> --to live --actor human` — step 1 of go-live: prints a
  challenge (includes forward certificate summary). Sign it, then re-run with
  `--signature <file>.sig` to complete the transition. Requires a fresh, matching forward
  certificate (newest evaluation for current identity+strategy must be a PASS, ≤10 sessions old,
  clean record + account hygiene since).
- `uv run algua research promote <name> --universe NAME --start D --end D` — gate
  `backtested -> candidate` on the **INTEGRITY FLOOR** and promote on pass (**factory soft gate**,
  see `docs/superpowers/specs/2026-08-10-strategy-factory-design.md`). BINDING for everyone: PIT
  universe required (`--universe`; non-PIT fails closed), a minimum holdout-observations floor
  (63 — underpowered holdouts fail closed), and **raw holdout Sharpe > 0**
  (`holdout_sharpe_floor`), plus the preflight raises (measured breadth via `backtest sweep`,
  default-on costs, declared feature_lookback, reproducible source, signal-panel parity, gated-
  universe subset, delisting handling). Everything statistical is RECORDED on every run as
  **ADVISORY** (`"advisory": true` on the check; `*_binding` fields mean armed/evaluated, NOT
  veto): `holdout_sharpe` (base `--min-holdout-sharpe`), `holdout_return`, and the ONE
  trial-aware quality signal — **deflated Sharpe (`dsr_evidence`) plus its bootstrap
  (`dsr_bootstrap`)**, whose trial count is `max(own lifetime sweep combos, funnel-wide combos in
  the 90-day window)`, every recorded sweep counting (failed gates and human-labelled runs
  included; `dsr_n_trials` on the decision). Making DSR binding is a separate owner decision. The
  FDR ledger, strategy-family governance (#222/#524, incl. `AGENT_NOVEL_MINT_CAP`), the breadth
  haircut, window stability, regime robustness and the idiosyncratic-alpha screen were removed
  (lean trim step 7, spec 2026-11-12 §4.7–4.9); their DB columns/tables stay and old gate rows
  still show their values. On the STRICT route the forward gate is the harsh threshold (Sharpe ≥
  max(0.5× holdout, 0.3) over 63 broker-clocked sessions). On the CAPPED experimental route the
  edge is judged only by this gate's out-of-sample holdout (Sharpe > 0, ≥63 bars) — a weak bar —
  while the five paper sessions prove mechanics, not edge; DSR is the quality measure there and the
  candidate binding bar. A passing run is the ONLY way an agent reaches `candidate`
  — `registry transition`
  REFUSES `backtested -> candidate` and `paper -> forward_tested` for EVERY actor
  (code `raw_edge_refused`, #682); the promote commands are the only paths. Breadth is always
  measured (`backtest sweep`), the universe always PIT, and a burned holdout stays burned.
- `uv run algua data ingest ... --from-file PATH` — register a local immutable snapshot.
- `uv run algua data ingest-bars --provider yfinance --symbols AAPL --start D --end D` — fetch
  historical bars into a parquet snapshot.
- `uv run algua data ingest-universe NAME --symbols AAPL,MSFT --effective-date D` — record
  point-in-time universe membership.
- `uv run algua data import-universe NAME --file constituents.csv` — bulk-import a PIT constituents
  CSV (`symbol,add_date,drop_date`; add inclusive, drop exclusive; multiple rows/symbol for
  re-additions, including delisted tickers) into the universe-snapshot timeline (one snapshot per
  change date). Universes are IMMUTABLE — a same-date membership conflict aborts before any write
  (corrections need a new name); an empty-membership change date is rejected (deferred limitation).
- `uv run algua data import-delistings --file delistings.csv` — import per-symbol terminal prices
  (`symbol,delisting_date,delisting_value`; value = per-share terminal proceeds in adj_close units,
  strictly > 0) as a point-in-time delistings snapshot. Backtests opt in with `--delistings NAME`: a
  held name whose bars end mid-backtest is realized at its terminal price and removed (no silent
  survivorship drop); a held-into-gap name WITHOUT a record fails closed. `--assume-terminal-last-close`
  realizes such a name at its last close instead on `backtest run/walk-forward/sweep` only; it is
  not a `research promote` option (the gate always fails closed).
- `uv run algua data import-bars --vendor firstrate --raw-dir DIR --adjusted-dir DIR --as-of TS` —
  bulk-import local vendor files (FirstRateData: per-symbol unadjusted + adjusted), normalized to
  the bar-schema as one consolidated snapshot. Streamed (bounded RAM); `adj_close` from the adjusted
  file (no corporate-action math yet).
- `--summary` (context-rot defense #349) — `backtest walk-forward`, `backtest sweep`, and
  `research promote` accept `--summary` to emit ONLY the decision-relevant scalars (drops the
  per-window/per-combo lists and the deep dsr_* gate diagnostics); the projected
  payload carries `"summary": true`. Prefer it for unattended operation; omit for full detail.
- `uv run algua data inspect [--summary|--dataset NAME|--snapshot-id ID]` — inspect data snapshots.
- `uv run algua data verify [--snapshot-id ID]` — power-loss backstop: read each snapshot's
  payload back from disk (full read-back) and check it against its record; emits per-snapshot
  JSON and exits non-zero if any snapshot is damaged.
- `uv run algua research knowledge search QUERY [--kind K] [--family F]` — one FTS5 search over
  every research record (hypotheses, attempts, negative results, gate verdicts, strategies,
  findings, run reports, sources). `research knowledge brief --idea ID | --text T` groups prior
  findings, failures, similar ideas and sources for a hypothesis: run it before authoring.
  `research knowledge finding add --title --statement --evidence REF... --limitations` records a
  synthesized finding (evidence refs and limitations required; correct with `--supersedes`, never
  edit). `finding list/show` read them. `record-cycle` (driver-facing) records a worker trailer's
  findings as `UNVERIFIED_WORKER`; `import-vault` is the one-shot vault migration. All advisory:
  no hit or finding carries gate, qualification or trading authority.
- `uv run algua research memory migrate-archive --mlflow-db PATH [--dry-run]` — one-shot copy of
  legacy MLflow-held research-memory archives into the write-once file archive
  (`<data_dir>/research-archive/`), SHA-verified; never modifies MLflow.
- MLflow is an optional extra (`uv sync --extra mlflow`) used only by `--track`; the registry
  `runs` table is the authoritative run record.
- `uv run algua research idea claim/record-outcome/link/depth/refuted/import/reclassify/scorecard`
  — the idea-pool ops the research loop runs each cycle: claim ideas off the pool before a run,
  record the outcome after, link an idea to the hypothesis that used it, read pool depth, list
  critic-refuted ideas, import/reclassify from the leap scratch pool, and roll up the scorecard.
  **Driver-facing** — the research/leap drivers and the merge-back drainer run these against
  authority; an agent never does.
- `uv run algua research inspirations accept/list/mark-used/mark-exhausted/export/import-vault/propose/write-yield`
  — the forage and leap drivers' commands over the inspirations queue, the registry
  `inspirations` table (v55): accept a foraged note (validated, then inserted), list/mark its
  lifecycle (`leaps` is derived from the idea pool's inspiration links), `export --dir` notes as
  Markdown (leap's scratch copy), and `import-vault` the pre-v55 vault notes once (idempotent,
  never overwrites). `propose`/`write-yield` still edit the vault's `inspirations/_sources.yaml`.
- Three timers drive the ideation engine unattended: `algua-research.timer` (every 6h, claims ideas
  and runs the research loop), `algua-leap.timer` (every 2h at `:30`, inspirations → structured
  hypotheses, depth-gated), `algua-forage.timer` (hourly checks at `:05`; its trusted driver bounds
  actual launches for refill/03:00 UTC refresh, web search → notes in the registry queue).
  Source schedules are not proof of installed timer state. A human steers the engine through two files: `.opencode/categories.txt`
  (the ideation category list) and `algua-kb/inspirations/_sources.yaml` (the venue registry).
- **Owner Inbox and dashboard:** the owner drops ideas into the registry Inbox with
  `research inbox add --url U | --file F | --text T [--title] [--note]` and reads it with
  `research inbox list`; every leap firing runs `research inbox intake` before its depth gate,
  writing each item exactly once as a `source_kind: human` inspiration (fresh owner ideas from the
  last 2 days bypass the depth gate). The owner dashboard lives in `web/` (a standalone uv
  project). Agents never run intake themselves; trading/gates/capital/data never read the Inbox.
- **The agent runtime is OpenCode, reached through ONE seam.** `.opencode/scripts/run_agent.sh` is
  the only invocation seam for the loop drivers. Models live in
  `.opencode/opencode.json`; agent definitions (research / leap / forage, plus the `author` and `interpret`
  subagents) live in `.opencode/agents/`. With `ALGUA_AGENT_SANDBOX=bwrap`, the seam adds a
  kernel write boundary; `auto` falls back to `none` when bwrap is unavailable. It does not
  isolate the network. The seam forbids every `ask` permission so an unattended run cannot
  block, and kills a run early on a
  terminal provider error instead of burning the whole timeout. Changing how an agent is launched
  means changing the seam, never a driver.
## Lifecycle stages

**Autonomous paper (owner direction, 2026-11-09):** normal paper operation never asks the owner
to sign. `risk configure paper --policy FILE` applies the valid paper-only account policy directly;
`risk restore paper --reason TEXT` is an explicit reconciled restoration with immutable history.
`paper qualify-experimental NAME` records passing historical-plus-five-session evidence as the
actual agent; `--preview` reads without recording. No human identity is fabricated. These commands
grant no live authority. Existing historical/forward integrity checks remain fixed for every actor;
the removed research/paper human overrides grant no exception. Live activation, live risk-policy changes/restoration and
capital increases still require their real-money human ceremonies.

`idea -> backtested -> candidate -> paper -> forward_tested -> live -> retired`
(plus allowed back-steps and `-> retired`). See `algua/contracts/lifecycle.py`.
`dormant` is a NON-terminal rest state for validated-but-resting strategies (entered only from
`live`/`paper`; recovers via `dormant -> paper`; gives up via `dormant -> retired`). Benching to
`dormant` needs a reason; `live -> dormant` requires the strategy be flat and atomically releases
its allocation. Unlike `retired` (the terminal tombstone), a `dormant` strategy can climb back out.
For an agent, BOTH the `backtested -> candidate` edge (research promote) AND the
`paper -> forward_tested` edge (paper promote) are token-gated: each requires a fresh passing
run that mints an identity-matched, single-use gate token; the raw `registry transition` refuses
both edges for every actor (#682).

## Fast delivery and proportional checks

Agent review suffices for routine engineering changes across the repository. Research workers
operate under the separate write restrictions above. Signer enrollment remains owner-controlled.

Owner direction (2026-11-04): iterate with focused regression/smoke checks. Do not require the
full test suite, CI completion, repeated independent reviews or formal readiness reports for every
small change. Run broader integration checks when the scope warrants them or the owner asks.
Pull requests run the default CI gate. The complete suite remains available through manual dispatch.
Preserve live authorization, execution lag, data integrity and other product safety controls.

Default test run: `uv run pytest -q` runs in parallel (`pytest-xdist`, `-n auto`) and skips tests
marked `slow` (>5s). Run the full set with `uv run pytest -q -m ""`; tests marked `serial` share one
worker. Workers are capped at 6 (`--maxprocesses=6`): 10 workers crashed a 7.6 GB Docker VM.
`algua.cli` does not import on macOS (`os.waitid`), so on macOS run pytest/mypy in Linux:
`docker run --rm -v "$PWD":/w -v algua-linux-venv:/venv -w /w -e UV_PROJECT_ENVIRONMENT=/venv -e UV_LINK_MODE=copy ghcr.io/astral-sh/uv:python3.12-bookworm uv run --frozen pytest -q`
(run `uv sync --frozen` in the same container first).

Available full check, when needed:
`uv run pytest -q -m "" && uv run ruff check . && uv run mypy algua && uv run lint-imports`

Two of those enforce structure, not style, and are worth knowing before you fight them:
- **`lint-imports`** — 31 contracts fixing the package layering (`cli` composes everything; nothing
  composes `cli`). Adding an import that breaks one is a design decision; do not add an exemption
  without saying why in the commit.
- **`tests/test_module_size_ratchet.py`** — a shrink-only size ratchet over every module ≥300 lines.
  Carved files cannot regrow and new god-files cannot appear silently. When it fails, prefer putting
  the change where it belongs, or carving; raising a pin is the last option and is meant to be
  visible in review.

## Dashboard

`web/` is the owner dashboard (Home / Strategies / Inbox PWA), a STANDALONE uv project with its
own `web/uv.lock`; NEVER add web deps to the root project (the root `uv.lock` is
dependency_hash identity). Its only seam to the platform is running the `algua` CLI as a
subprocess and serving its JSON (`fleet health`, `fleet equity` — the P&L-indexed portfolio curve
— registry/gate reads, `research inbox list`). Its writes are the owner's Inbox and push
subscriptions; both require the owner identity and same-origin guard. Inbox writes run
`research inbox add`; the `Tailscale-User-Login` header stamped by `tailscale serve` must equal
`ALGUA_WEB_OWNER_LOGIN`. In production the backend listens only on a Unix
socket behind `tailscale serve` (`deploy/systemd/algua-web.service`, details in `web/README.md`).
When a change touches `web/`, also run `uv run --project web pytest web/backend/tests -q` and
`cd web/frontend && npm run check && npm run build`.

## Company context

Business context for this project — what Nix is, who the client is, what the
current bet is — lives in the company knowledgebase at `~/Projects/nix`.

- Venture note: `ventures/Algua.md`
- Company: `company/Nix.md`, `company/Current Bet.md`

Do not duplicate that context here, and do not write project research there —
see `~/Projects/nix/_meta/project-kb-boundary.md`.
