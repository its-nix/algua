# Algua architecture — implementation map and target design

**Product authority:** [Vision of Record](PRD.md). This document maps current implementation;
the [September reconciliation](vision-reconciliation.md) preserves the earlier gap assessment.
Use this map and source/tests for implementation status, and PRD §25 for the development sequence.
Present operating permissions are defined in `AGENTS.md`, `CLAUDE.md` and the operating playbook.

**Evidence baseline:** source, tests and merged changes through `a062a66` (PRs #719–#726).
The October 2026 approved product direction is incorporated here and in the PRD; target design is
explicitly separated from implemented behavior. Source inspection establishes capabilities and
refusals, not deployment or unattended acceptance. The September reconciliation is dated context;
its older artifact, capital-policy and CODEOWNERS observations must be read against current source.
This map grants no operating, deployment, capital or activation permission.

**Targeted reconciliation, 2026-11-15:** source `3d28f07` includes PR #837's Sharadar ingestion;
historical acceptance records and current operator admission were also inspected for the daily
roadmap. This is not a fresh VPS/service audit. [PRD §25](PRD.md#25-development-sequence) now
prioritizes one qualified-data daily research-to-paper path and observed recovery in two tracks.
Live eligibility and full machine acceptance remain separate.

**Owner alignment, 2026-11-14:** the experimental-delivery target combines historical economic
qualification with approximately five completed scheduled paper sessions for operational
qualification, as described in PRD §16. Current main provides the separate opt-in
[capped live route](agent/capped-live.md) and [layered risk controller](agent/layered-risk.md).
The strict forward gate retains its meaning; capped qualification does not manufacture that
certificate. The opted-in 10%-reduction/20%-halt policy differs from legacy generic defaults.

**Read this before adding anything.** It tells you which package owns what, and where the
extension points are. If you find yourself editing a core file to add a provider, broker, calendar,
tracker or command, stop — there is almost certainly a registration seam for it below.

The boundaries here are **enforced, not advisory**: 29 import-linter contracts
(`uv run lint-imports`) and a per-module size ratchet (`tests/test_module_size_ratchet.py`). If your
change fights a boundary, the boundary is usually right.

---

## The shape

The target is a **modular monolith + isolated live runtime + background workers** (PRD §6).
The existing package boundaries support that direction. Isolated immutable deployment execution
is still partial: the [artifact-freeze design](superpowers/specs/2026-09-22-artifact-freeze-design.md)
separates a frozen decision planner from the current supervisor. The initial pure planner seam and
explicit deployment epochs are shipped: new paper intake prepares, verifies offline and binds a
frozen Story 1.3b descriptor (earlier working-tree deployments keep theirs), ticks and forward
evaluations carry its append-only deployment ID, and certificates cannot cross epochs. A frozen
paper tenant's planner runs each dispatched phase in a fresh child process launched from its verified
bundle and environment (`algua/live/frozen_dispatch.py`); the current supervisor re-derives every
strategy-free risk wall and owns all effects. Working-tree deployments still import the mutable
working tree and refuse a deployment-aware tick when that tree or environment drifts. Every frozen
planner attempt the supervisor decides to run a child for is recorded append-only (phases it
settles itself are not) and each frozen tick links its final invocation; forward evidence for a
frozen deployment counts only linked ticks, and `paper promote` qualifies it from its
recorded descriptor and freshly verified content, never the checkout (the raw `registry transition`
edge refuses it). The raw registry go-live route still refuses frozen deployments; the separate human-signed
[capped live connector](agent/capped-live.md) accepts an exact frozen deployment under the approved
experimental profile. It does not mint a strict forward certificate.

On the STRICT route the forward gate is the harsh threshold (Sharpe ≥ max(0.5× holdout, 0.3) over 63 broker-clocked sessions). On the CAPPED experimental route the edge is judged only by the research gate's out-of-sample holdout (Sharpe > 0, ≥63 bars). That is a weak bar. The five paper sessions prove mechanics, not edge. The deflated-Sharpe signal (DSR + bootstrap; trials = max(own lifetime sweep combos, funnel-wide combos in the 90-day window)) recorded by the research gate is advisory — the one trial-aware quality measure, and a candidate for a future binding bar (an owner decision).

The shipped frozen-paper slice includes the two-phase planner boundary, verified immutable
content/environments, child execution and deployment-bound operational evidence/qualification
(Stories 1.3a–d). Existing migration-time tenants remain an explicit unmigrated cohort. The supervisor retains broker access, reconciliation and account-wide
risk controls. Development and deployed artifacts belong to one product/repository; no production
fork is required.

Algua is a lifecycle: an idea becomes a backtest, a backtest becomes a gated candidate, a candidate
paper-trades, and only a human with a signed challenge puts it live. The packages follow that arc.

```
                 contracts ── the vocabulary (Protocols, lifecycle stages). Imports NOTHING.
                     │
    ┌────────────────┼──────────────────┬───────────────────┐
    │                │                  │                   │
  data          features/portfolio   backtest            calendar
  (bars,        (signals,            (simulate + score)  (sessions)
   universes,    construction)          │
   snapshots)         │                 │
    └────────────────┴─────────────────┘
                     │
                 research ── the statistical gate (does this edge survive scrutiny?)
                     │
                 registry ── the lifecycle authority: stages, gates, allocations, approvals
                     │
    ┌────────────────┴──────────────────┐
    │                                   │
  execution                          operator
  (brokers, orders, ledgers)         (the autonomous loop: schedule, merge-back)
    │                                   │
   live ── the tick engine both paper and live lanes run on
    │
   cli ── the ONLY way in. Every command emits JSON on stdout.
```

**The one-way rule:** `cli` composes everything; nothing composes `cli`. Domain packages never
import `algua.cli`. The last exception (`registry/human_actor.py`, debt #592) was deleted with the
signed human-actor override, so the registry's side is now contracted ("registry stays off the cli
layer").

### Three harnesses, one product

| Owner | Owns | Boundary |
|---|---|---|
| **Hermes / Nix OS** | Company/project engineering, engine/data/security/UI development, CI/CD maintenance, aggregate health and incident repair | Engineering changes and releases retain applicable review and enforcement; runtime evidence cannot grant authority. |
| **OpenCode** | Independent research campaigns, ideation, strategy authorship, interpretation, quant review and learning | Bounded JSON CLI jobs and approved strategy/metadata authorship; no trusted engine/gate edits or brokerage access. Research must work while Hermes is offline. |
| **Algua** | Deterministic data, simulation, score validation, gates, registry, portfolio/risk, execution and reconciliation | Numerical results and effects come from validated domain code, never an agent's claimed verdict. Trading does not depend on an agent session remaining available. |

Todoist is the shared execution board for engineering agents and Lior for this phase; GitHub holds
code/review/evidence. Hermes retains its engineering role without a competing authoritative board.
Research knowledge has one authority, the SQLite registry (see "Research knowledge" below).
This responsibility map
does not expand agent operating permissions. It requires no second orchestrator,
research database, MLflow instance, execution fork or speculative service split.

---

## Research knowledge

One authority: the SQLite registry. Large immutable artifacts sit beside it as files whose
SHA-256 the referencing rows record.

| record | where | written by |
|---|---|---|
| hypotheses, attempts, outcomes | `ideas`, `idea_attempts` | leap driver, research driver |
| evaluations (every variant) | `runs`, `run_metrics`, series tables | `backtest run/walk-forward/sweep` |
| gate verdicts, holdout and trial accounting | `gate_evaluations`, holdout tables | `research promote`, `paper promote` |
| failures and discarded ideas | `negative_results` | gate-fail capture, leap critic, `research log record` |
| sources | `inspirations`, `idea_inspirations` | forage/leap drivers, owner Inbox intake |
| synthesized findings, run reports, notes | `research_findings` (append-only; supersede to correct) | `research knowledge finding add`, worker trailer via the driver, `import-vault` |
| retained worker evidence | `<data_dir>/research-archive/<cycle>/public-evidence.json` (write-once, SHA-256 in the receipt) | `research memory` archive |

Retrieval is one interface: `research knowledge search` (an FTS5/BM25 index built in a TEMP
table per query, so there is no persisted index to sync) and `research knowledge brief`, which
the research prompt runs before authoring. `research idea dedup-check` returns
`related_knowledge`. The dashboard exposes `/api/knowledge/search`. Embeddings were not added:
FTS5 covers the current corpus, and an embedding store would be a second index to keep in sync.

A finding cites typed evidence references (`negative_results:12`, `runs:40`,
`archive:<cycle>/public-evidence.json#sha256=…`, `git:<path>@<blob>`) and states its
limitations. Worker findings enter only through the trusted driver as `UNVERIFIED_WORKER`, with
refs restricted to the cycle's own scratch runs or rows that predate its claim. No finding or
search hit carries gate, qualification or trading authority.

---

## What each package owns

| package | owns | do NOT put here |
|---|---|---|
| `contracts` | Protocols, lifecycle stages/transitions, the bar schema. Imports nothing from algua. | anything with I/O or a dependency |
| `primitives` | stdlib-only leaves: `flock`, `atomic_io`, `retry`, `timeparse`. Anything may import it. | anything importing algua |
| `config` | `Settings` (env-driven) and `get_settings()` | reading settings at import time — see the calendar seam |
| `data` | providers, importers, snapshots, PIT universes, the immutable store | decision logic; `data` is the **hindsight lane** and is walled off from decision lanes |
| `features` / `portfolio` | signal computation; weight construction | I/O, registry, cli |
| `backtest` | `simulate`/`run`, PIT masking (`pit_view`), the fast/canonical dual path + parity guard (`decision_path`), windowing (`walkforward`) | registry access, tracking, live/execution |
| `calendar` | `MarketCalendar` + the settings-honouring `get_calendar()` factory | cli or registry imports |
| `research` | the statistical gate: the integrity floor, DSR (the advisory trial-aware signal), forward gates | registry imports (`research` never imports `registry`) |
| `registry` | **the lifecycle authority**: stages, transitions, gate tokens, allocations, approvals, the SQLite schema | live-lane imports |
| `execution` | broker adapters, order state, ledgers, sizing, flatten/drain | cli imports |
| `live` | the shared tick engine (`run_tick`), book exposure | cli imports |
| `risk` | limits, breaches, kill-switch, global halt, peaks, book breaker | cli or live-lane imports |
| `operator` | the autonomous loop: session gating, merge-back saga, loop health | cli imports |
| `evaluation` | shared task bodies (`backtest_run`, `sweep_run`) + input resolution, importable by BOTH cli and registry | cli imports |
| `knowledge` | pure Markdown parsing/rendering: the optional Obsidian export (`strategy doc`), the one-shot vault importers (`vault_import`), the inspiration-note format (validation; notes live in the registry `inspirations` table) and the sources registry (`algua-kb/inspirations/_sources.yaml`), and the owner-Inbox note builder (`inbox_notes`) | imports of cli/registry/backtest/live/execution; anything research or trading reads back |
| `tracking` | the `ExperimentTracker` seam (optional MLflow backend behind `--track`) and the hash-verified research-memory file archive (`research_archive`) | treating recorded results as promotion authority; making ordinary research depend on MLflow |
| `audit` / `observability` | operational events and structured telemetry | granting permissions from runtime evidence |
| `cli` | typer commands, the JSON envelope, flag resolution | domain logic — extract it |

---

## Real free data, complete system semantics

The first tier is approximately two years of real daily yfinance OHLCV for 150–300 selected
symbols. Keep the complete intended research, multimodal, portfolio, learning, monitor, release
and recovery architecture; data limitations constrain claims and gate eligibility rather than
reducing the system to a synthetic demonstration. Hourly operation remains part of the first
complete architecture; the pilot starts with end-of-day decisions and next-session execution.

`data/research_provenance.py` defines `pilot_real_proxy`, `synthetic_fixture` and the reserved
`verified_pit` tier vocabulary. The canonical `pilot-provenance/v1` envelope records provider,
coverage, universe method and limitations. Declared bars bind observed symbols/coverage and
metadata into snapshot identity through `data/provenance_binding.py` and the existing store and
manifest; legacy unlabeled snapshots remain unknown rather than silently relabeled. Writes
claiming verified PIT are refused because no verifier exists. Metadata validation is not proof
of market truth or payload integrity.

`scripts/pilot_proxy.py`, `pilot_proxy_source.py` and `pilot_proxy_audit.py` provide the bounded
acquisition recipe: preserve source bytes/time/digest and full selection accounting, probe first,
limit requests/retries, keep failed symbols visible, use the bars CLI in an isolated environment,
and audit exact-ID readback, logical/physical hashes and coverage/gaps. The merged
[recipe evidence](development/stories/real-proxy-dataset-recipe.md) records snapshot
`baaa116a36acee68`, 150 selected symbols, 75,150 rows and 501 XNYS sessions from 2024-10-31 through
2026-10-30. That is a current S&P 400 proxy, not historical small/mid-cap eligibility. Fresh vendor
downloads have shown adjustment differences; reproduce the pinned payload instead of assuming
reacquisition gives identical data. These are recorded acquisition results, not a new payload audit.

The November 15 owner-approved qualified universe is approximately 1,000 liquid US common stocks,
computed per historical date with explicit predeclared price/liquidity/listing-age rules and stable
security identities. S&P 400 membership and the older fixed $0.5–10B market-cap restriction are
not required. Exact rules must be frozen before strategy-return evaluation (PRD §12). The pilot
cannot verify historical eligibility, delistings or event knowledge times. Preserve all seven
pilot limitations, including revisable adjusted closes and unverified corporate actions. Retrieval
time is not historical knowledge time. Genuine source data is required for economic experiments;
synthetic news/model fixtures exercise interfaces only.

Target propagation carries the exact tier, snapshot, coverage, method and limitations through every
experiment, campaign and UI result. Currently bars ingestion and opt-in board metadata disclosure
are delivered; full downstream propagation is partial. Keep campaign inputs fixed and operational
refreshes separate. A later approved provider adds PIT/security/delisting/event depth through the
same seams, without rewriting the research/portfolio engine or changing the
[frozen bars contract](contracts/bar-schema.md). `get_bars` still lacks historical revision-as-of
selection; a pinned vendor-restated history must not be called historically PIT-correct.

PR #837 (`3d28f07`) adds Sharadar daily bars and selected ARQ fundamentals ingestion through
the existing seams. Merged ingestion is distinct from verified installation, paid adverse-case
coverage, stable historical identities/universes, action/terminal economics and promotion-bound
verification. The [agreed daily price-only PIT standard](superpowers/specs/2026-11-12-pit-data-pipeline-design.md)
accepts its explicitly recorded restatement residual only after its required checks pass; it does
not qualify fundamental revision/availability semantics. Those implementations and acceptance
remain separate tasks. Existing proxy snapshots are not relabeled or silently replaced.

## Unified context and finite scores

The target is one authored prediction interface for rules, statistics, ML/DL, fundamentals,
news/filings and combinations: declared as-of inputs and model pins → finite per-symbol scores →
deterministic construction → portfolio/risk → permitted execution. No inference-time training or
implicit vendor/network fetch belongs in a strategy. Add modalities through explicit typed data
adapters/declarations rather than permanent mutually exclusive strategy APIs.

**Implemented research boundary (PRs #725–#726):**

- `contracts/strategy_context.py` supplies `AsOfView`, `AsOfContext`, `ResearchStrategy` and shared
  score validation. Context includes aware `decision_ts`/`first_decision_ts`, eligible universe,
  immutable snapshot identities, defensive feature/model copies and verified model bytes/provenance.
  News/fundamentals use existing PIT masks. Their old ingestion CLI and bundled strategies were
  removed pending redesign; [Sharadar research ingestion](sharadar.md) now supplies selected ARQ
  facts with an explicitly assumed filing lag, not verified PIT evidence. News ingestion remains
  deferred. Models must be trained no later than the first decision.
  `as_of` is the decision cutoff. Daily UTC-midnight bar labels are not fabricated availability times.
- `strategies/context_loader.py` binds `STRATEGY_INTERFACE = "context_v1"` and `score(context)`;
  a context module cannot also expose `signal` or `signal_panel`. `contracts/strategy_identity.py`
  binds the interface while preserving legacy config hashes. `StrategyConfig` remains compatible;
  context scorers can combine bars, fundamentals, news and the existing pinned-model lane.
- `backtest/run_inputs.py` captures each required source once per top-level run, checks snapshot
  identity drift and freezes input bytes. Decisions, windows, combinations and benchmarks consume
  separate copies of the same captured data. `backtest/context.py` builds masked contexts for the
  canonical decision loop; the existing construction, overlays, capacity and gross-utilization
  controls still produce weights. The engine retains `t → t+1`; context scoring does not license
  an unverified vectorized shortcut.
- Outputs are a real numeric Series with unique symbol strings, finite values and no out-of-universe
  symbol. Missing required modalities/pins, future-known inputs, model tampering and identity drift
  fail closed. The composer in `research/multimodal_context.py` and the actual backtest share these
  score rules. Tests cover combined inputs, future masks, defensive copies, first-fill timing,
  captured-source drift and input reuse across windows/combinations.

Prepared local model bytes also have a thin [artifact CLI](agent/model-artifacts.md):
`model register`, explicit-version `model show` and per-name `model list` call the existing
filesystem model registry. Six closed declared training fields accompany opaque bytes; outputs
expose the exact pin and minimal public metadata. This supplies local registration/inspection,
not training, deserialization, PIT qualification, MLflow publication or cross-cycle model transport.

The separate [offline linear producer](agent/model-training.md) composes verified local snapshots,
the pure pooled fitter and existing immutable registration at the CLI. Its approved fixed-vintage
historical-proxy cutoff is the last complete target session's XNYS close; source and fit clocks
remain separate and historical availability stays UNKNOWN. A pure context helper applies the
exact pin through the unchanged canonical loader/backtest. It grants no qualification or trading authority.

**Still partial:** legacy strategies retain their exclusive signal branches and a transitional
`LegacyStrategyAdapter`. Remove them only after every supported strategy has score/weight/decision
and identity parity on pinned inputs. General modality registration, filings/alternative inputs
and complete family migration are targets. The authored loader currently maps the existing
`needs_*` flags and single `model_ref`, not an unrestricted modality/model registry.

Context **signal parameter overrides are refused**, including shared grid validation and CLI
paths, before evaluation/trial/holdout/evidence effects: `score(context)` has no reviewed signal
parameter binding. Construction and overlay grids keep their explicit supported channels; legacy
signal tuning remains. Model-backed sweep/walk-forward stays unsupported. Do not report these as
delivered context signal/ML grids. `strategies/tradable.py` refuses context paper/live/frozen
execution, and retains legacy sidecar/model trading refusals. The frozen wire, deployment identity
and temporal/lane-parity migration remain target work. The real-bars exercise with synthetic
news/model inputs demonstrates controls, not genuine combined-market-data returns or forward evidence.

## Portfolio, factory and cumulative learning targets

Two deterministic portfolio levels stay separate. Within-strategy construction converts scores
into weights using declared policies, optional exits/overlays, cash and conservative sizing.
Across-strategy allocation budgets independently qualified edges, initially with simple capped,
volatility-aware weights and overlap controls. Aggregate to one account target, net shared
holdings, and enforce concentration, liquidity, turnover, available cash and gross/net constraints
before order sizing. A zero-candidate or infeasible case can yield all cash. Daily reevaluation does
not require daily trading; holding periods, hysteresis and cost thresholds are explicit. SL/TP is
optional research, not the organizing contract. Backtest/paper decisions must agree; allocation
estimates cannot use future observations.

Current `portfolio/construction.py`, overlays, `registry/allocations.py`, planner and account book
controls are foundations, not proof of this integrated allocator. The inspected base does not
establish capped volatility/overlap allocation and aggregated account-target parity as complete.

The target OpenCode factory runs observe prior evidence → choose bounded campaign → hypothesize
with mechanism/falsifier/family/trial budget → author in isolation → cheap deterministic screening
→ rigorous evaluation → independent quant review → persist outcome/lineage → choose next work.
Use a broad menu of families with a novelty reserve; allocate CPU/GPU, storage, wall time and model
spend from measured yield and learning. Use agent sessions for reasoning, batch programs for
numerics. Trial and family/search-breadth accounting survives unsuccessful screening and retries.

Existing `registry/idea_attempts.py` has fenced claims, attempt outcomes, reaping and retry caps;
`idea_scorecard.py`, tracking and knowledge provide feedback foundations. They do not establish
complete durable recording of every variant or causal learning across autonomous cycles. Keep
errors, exclusions, duplicates, abandoned/unfinished work and negative economics separate. A next
campaign must cite prior evidence and explain its changed choice; measure diversity, repeatability,
valid/attempted throughput and cost, stage yield, failures/recovery and reused learning together.

Target one durable systemd research initiator with role-scoped bounded workers, idempotent cycle
IDs/checkpoints and bounded retries. Existing `deploy/systemd/algua-{research,leap,forage}.timer`
and `.opencode/scripts/run_agent.sh` are shipped machinery. The runtime/model seam stays in that
script and `.opencode/opencode.json`; this is not evidence of a completed single-initiator cutover
or live service configuration. Market-session operation and necessary trusted queues keep separate
clocks/locks. Hermes monitors aggregate health and owns engineering incidents, not each trial.

Current refill behavior (2026-11-13): the forage timer checks hourly at :05; `--scheduled` uses
the actual eligible research menu, not open-pool depth. It permits at most two launches per UTC
day with a two-hour cooldown, for an empty eligible queue or the 03 UTC refresh. Failed launches
consume durable reservations. Manual foraging remains explicit. Accepted-note digests distinguish
declared feasible, blocked and unknown recipes; these are source-fit labels, never empirical
results or qualification.
Source retry identities bind content, verified profile and an explicit capability-file fingerprint
(`operator/source_selection.py`), so unrelated deployments do not erase retry history. Extend that
manifest when implementing a new recipe capability. Migration from old commit-based keys resets
advisory retry counters once; durable criticism and experiment evidence are retained.
The manifest also binds leap's skill review policy: changing that file legitimately reopens
advisory source reviews; unrelated deployments still do not. Forage receives up to six prior
review gaps for its selected categories, each bounded to 1,000 characters, as untrusted search
context. Missing feedback is visible but does not stop forage. Leap separately assesses faithful
replication and at most one source-motivated, explicitly labelled extension per offered source;
the existing feasibility, semantic dedup/refutation and qualification checks remain binding.
Conceptual `auto:leap_critic` / `CRITIC:untestable` discards without strategy/evaluation links remain
required context for an unattempted idea's first trial rather than a permanent veto. Current-data
preflight must recheck them. Actual attempts, empirical/manual and other critic rejections retain
their dedup barriers; promotion gates are unchanged.

## Strategy-first monitor: delivered and target

The private monitor home is now the strategy-first view (PR #722), with secondary diagnostics
and operational warnings and no bottom four-tab navigation. `registry/strategy_board.py` and
`/api/strategy-board` project one row per stable strategy ID, joined to its **latest** gate run
by identity/time, never the best past metric or a reusable name. Stage/family filtering and stable-ID
drilldown are delivered. Missing/non-finite metrics stay unavailable; an observed zero remains zero.

PRs #723–#724 add opt-in `runs board --include-evidence` /
`/api/strategy-board?include_evidence=true`, consumed by `StrategyBoard.tsx`. The extension shows
requested evaluation/timeframe/schema, lineage-checked OOS interval/count and exact-snapshot
provenance/coverage/all limitations. Atomic VALID/INVALID/UNAVAILABLE wrappers fail closed on
malformed, conflicting or missing metadata. `data/board_provenance.py` reads manifest metadata,
not payloads; metadata-bound validity is neither a payload audit nor PIT certification. Missing
legacy evidence is never inferred from a newer snapshot or provider name.

**Comparison remains UNKNOWN and metric sorting is disabled**: historical cost and homogeneous
comparison context are unavailable, even on metadata-valid rows. Server lifecycle order remains.
The approved target permits exploratory sorting by observed OOS Sharpe/return/drawdown only within
comparable cohorts, with data-tier/timeframe filters, unranked unknowns and distinct backtest,
paper and live evidence. Full lineage/run/search-breadth, portfolio-contribution, deployment/CI
and risk drilldowns remain integration targets. UI ordering must never feed promotion, family
classification or an expected-profit claim. Keyboard, loading/error/stale/unknown, identity and
390/860/1440 viewport scenarios have source tests/scripts; this inspection does not certify a
running deployment or the complete operational UX target.

## Isolation, release and recovery acceptance

Frozen-paper child execution already provides pinned bundles/environments, a replacement
environment, validated wire results, supervisor-owned risk/effects, bounded output/deadlines and
recorded invocations. `live/frozen_invocation.py` launches through `primitives/contained_process.py`;
that process-group containment is **not** a no-network/no-filesystem-authority sandbox. Legacy
working-tree execution and the research authoring sandbox are distinct boundaries.

Before broader automatic trusted execution of generated strategy Python, prove an enforced
credential-free, network-denied, broker/registry-write-denied boundary around every authoritative
strategy load/evaluation, with typed validated output. Hostile-code tests must reach the actual
boundary, not just an authoring worktree. Missing kernel isolation must fail closed. This is an
acceptance blocker; source hashes, prompts, allowlists and fresh processes do not satisfy it.

Root CI is implemented in `.github/workflows/ci.yml` (including PR #720).
The target release chain additionally needs independent review and CI bound to the exact reviewed
and integrated source, immutable artifact digests, isolated untrusted PR execution, serialized safe
paper release, smoke/health verification and known-good recovery. A green CI run or an ordinary
software auto-merge does not demonstrate immutable paper CI/CD. Paper releases must not silently
change live artifacts. Rollback is conditional on schema compatibility; forward-only migration
requires safe halt/forward repair rather than an unsafe downgrade. These are release properties,
not new operating permissions or instructions.

Hermes closes engineering incidents only after reproduction, a regression test, bounded repair,
independent verification and observed authorized-release recovery. Aggregate telemetry/evidence IDs
connect the incident to the result without altering experiment rows. Inject worker crash, refresh
failure, CI failure and paper-release failure; verify bounded retries, idempotency, no duplicate
orders, durable failure reasons and recovery/safe state. Historical accelerated replay and actual
scheduled paper ticks require separate evidence; only genuine elapsed broker-clock observations
can qualify forward operation.

## Implementation and acceptance boundary

| Area | Recorded implementation / evidence (baseline and targeted updates above) | Remaining target / evidence limit |
|---|---|---|
| Data (PRs #719, #721, #837) | Typed bars provenance/identity, bounded real-proxy acquisition and Sharadar bars/selected ARQ ingestion | Installed/paid adverse-case acceptance, historical identities/actions/universes and promotion-bound PIT verification remain separate; fundamental PIT is not qualified. |
| Context (PRs #725–#726) | Composer, actual loader/scorer/canonical backtest, immutable shared inputs and refusal controls | Legacy/family migration, signal parameter binding and frozen/paper/live migration incomplete; model sweeps refused. |
| Board (PRs #722–#724) | Strategy-first UI, stable identity, latest evidence, opt-in provenance/OOS disclosure | Honest non-comparability; sorting and broader integrated target not accepted. |
| Portfolio / memory / factory | Construction, allocations, risk, attempts, scorecards, tracking/KB and operator primitives | Integrated allocator, comprehensive learning and one independent factory require system evidence. |
| Execution / release / repair | Frozen-paper reproducibility/evidence, current supervisor, CI and operational controls | Authoritative strategy sandbox, safe immutable paper release/recovery and closed repair loop not accepted. |
| Capital / live (November 8 update) | Signed capped frozen-live connector, explicit instruments and opt-in layered account guards | Actual USD ceiling/instruments, qualifying evidence, immutable deployment anchor and activation remain owner/deployment inputs. Legacy defaults remain. |
| Unattended machine | Four empirical proxy-data cycles recorded on November 5; 100 distinct configurations recorded in a separate November 4 engineering benchmark | Historical cycle threshold met; benchmark is not an OpenCode campaign or 100 independent hypotheses. Current runtime health, integrated learning/isolation and full acceptance remain unestablished. |

The architecture dependency order is data/provenance and canonical direction → context and
portfolio → authoritative strategy isolation → independent factory/learning → paper release,
monitor and incident feedback → integrated acceptance. It sits within PRD §25's eight phases.
Machine acceptance (PRD §23) can succeed on limited real data with honest refusals and isolated
integration mechanics; it does not establish investment acceptance. Investment needs adequate PIT,
OOS/multiple-testing and actual forward evidence, reproducible immutable live identity, signer
protection, capital/risk enforcement and reconciled broker state plus authenticated human activation.
The 72-hour safe-operation objective remains separate from component counts. No data purchase,
capital change, runtime change or trading activation follows from this architecture.

For this phase, PRD §25 narrows the next milestone to the daily research-to-paper path, with
minimum actual-cycle memory reuse, broker/release recovery and 72-hour operation or safe halt.
Research/data and operations advance in parallel; hourly/multimodal/portfolio expansion remains
later. This does not narrow §23's full machine acceptance or waive strategy isolation. Preserve
the [historical cycle evidence](acceptance/research-vps-cycles.md) and the separately scoped
[sweep benchmark](acceptance/real-sweep-benchmark.md), rather than repeating work to satisfy stale counters.

The implementation claims above are grounded in the files named in each section and
`tests/test_{pilot_proxy,research_provenance,provenance_edges,multimodal_context,score_context_backtest,board_snapshot_provenance}.py`,
`tests/registry/test_strategy_board_evidence.py`, and the board/leaderboard UI tests. Historical
acceptance notes retain their original scope; merged source/refusal tests determine current status.

---

## How to add things

### A data provider
`algua/data/providers/` — implement the provider, then register it:
```python
register_provider("myvendor", lambda settings: MyProvider(...))
```
`get_provider(name, settings)` resolves it. The built-ins register themselves the same way, so
your factory is not a second-class citizen — see the tracker section below for the one
unavoidable two-line cost (an import so your registration actually runs).

### A bulk importer
`algua/data/importers/` — same shape: `register_importer("myvendor", factory)`.

### A broker
`algua/execution/broker_factory.py` — add a `BrokerKind` member and register a `BrokerSpec`:
```python
register_broker(BrokerKind.MY_VENUE, BrokerSpec(
    key_field="my_api_key", secret_field="my_api_secret", url_field="my_url",
    construct=MyBroker, missing_credentials="...",
))
```
The registry is **closed and enum-keyed on purpose**: a config flag able to swap paper for live at
runtime would be a hazard, not a feature. Declare the host allowlist (`_ALLOWED_HOSTS`) on the
adapter — the base class enforces https + allowlisted host.

### An experiment tracker
MLflow is an **optional extra** (`uv sync --extra mlflow`), used only when a run passes `--track`.
Without it, `--track` reports a tracking error in the JSON and the registry run row is still
written; nothing else imports MLflow. `algua/tracking/` — implement the `ExperimentTracker` Protocol in **its own module**, then
`register_tracker("mybackend", MyTracker)`. `tracking_backend` in settings selects it.
Return `TRACKING_SKIPPED` from a no-op backend so the JSON reports "skipped", not a null run id.

**Two lines land in `tracking/factory.py`** — an import and the `register_tracker` call. That is the
whole core-file cost, and it is a *declaration that the backend exists*, not a change to any logic:
Python needs something to import your module before its registration can run. (Entry points would
remove even that, and would be over-engineering while every backend ships in-tree.) The same shape
applies to providers, importers and brokers.

**Expect the size ratchet to push you into a new file.** `tests/test_module_size_ratchet.py` pins
every module ≥300 lines at its current size, and several are pinned at *exactly* their length — so
appending a class to an existing module often fails the gate. That is the ratchet working: the new
thing belongs in its own module. Check `wc -l` before you plan to extend a large file.

### A trading calendar
There is one implementation and one selector (`ALGUA_EXCHANGE`), so there is **no registry** — just
`get_calendar()`, which reads settings **per call, never at import**. An import-time read binds the
value before a test's `monkeypatch.setenv` can take effect; that is how a go-live guard was once
silently disarmed.

### A strategy
`algua/strategies/<category>/<name>.py` — see the `author-a-strategy` skill. A strategy declares
`CONFIG` and a named construction policy. Legacy modules expose `signal()`; research context
modules declare `STRATEGY_INTERFACE = "context_v1"` and expose `score(context)` through the bounded
integration described above. Context modules are not paper/live eligible. Strategy code never
touches `algua.data` directly.

### An overlay policy
The seam is three files: `algua/portfolio/overlays.py` (types, invariants, the `_OVERLAYS`
registry, `resolve_overlays`), `algua/portfolio/overlay_policies.py` (the two bundled policies —
`trailing_stop`, `regime_gate` — plus their validators and lookbacks), and
`algua/portfolio/overlay_validation.py` (`OverlayError` + the shared param-domain helpers). An
overlay is `(weights, view, params) -> weights`, applied in declared order inside
`LoadedStrategy.construct()` AFTER the construction policy and BEFORE the capacity cap. To add one,
implement the policy function, its param validator and its `lookback(params)` in
`overlay_policies.py`, then register it in `_OVERLAYS` in `overlays.py` (static dict, no runtime
registration: the module source is hashed into strategy identity — all three files are
CODEOWNERS-protected). It must be **tighten-only** — never add a symbol, scale up, flip a side or
emit NaN — and `apply_overlays` enforces that after every policy. A strategy opts in with
`overlays=[OverlaySpec(policy=..., params=...)]`; sweeps tune it as `overlay.<i>.<key>`.

### A CLI command
`algua/cli/<area>_cmd.py`. **Command modules may not import each other** — that contract is real and
has zero escapes. If two commands need the same body, the body belongs in a domain package
(`evaluation/`, `registry/`, `operator/`) and both import it from there. That is what
`evaluation/sweep_run.py` and `registry/promote_run.py` are.

### An ideation category
One line in `.opencode/categories.txt` and at least one venue covering it in
`algua-kb/inspirations/_sources.yaml`; the research launcher's claim round-robin and the forage rotation
both key on the slug.

---

## The walls (why a change might be refused)

- **Vision versus authority** — PRD §§18–19 describe intended autonomy. Today's authenticated
  live gate and merge allowlists remain binding. The research worker stops at `candidate`;
  gated operational commands may reach `forward_tested`. Broader repair/deployment permission
  needs explicit implementation and review.
- **PIT / anti-look-ahead** — `backtest/pit_view.py` masks universe, fundamentals and news as-of each
  decision instant; `backtest/engine.py` shifts decisions `t → t+1`. `decision_path.py`'s parity
  guard is what licenses the fast vectorised path: it proves the fast path agrees with the canonical
  loop, so weakening it silently licenses wrong numbers.
- **Overlays are tighten-only** — `portfolio/overlays.py::apply_overlays` rejects any policy output
  that adds a symbol, increases `|weight|`, flips a sign or is non-finite. That is what lets the
  #135 risk rails run once, inside construction, and stay valid after any overlay chain.
- **Single-use holdout (#192)** — `backtest/grid.py`'s index is the date-index truth that
  `holdout_window` reproduces; a holdout is burned on peek and cannot be re-read.
- **The paper→live wall** — an agent may drive the lifecycle up to `forward_tested` and **never**
  put a strategy live. `forward_tested → live` needs a verified human signature plus a fresh forward
  certificate.
- **Lane parity** — paper is the rehearsal for live, so both lanes must enforce the same invariants.
  `tests/test_lane_parity.py` asserts it structurally, because a fix reaching one lane and not the
  other is silent (that is exactly what happened in #559/#601). Every book exit of either lane
  drains the strategy's own resting orders before it sheds its allocation:
  `transition_strategy` selects the source lane's guard itself through
  `execution/lane_exit.select_exit_guard` (`paper_exit_drain.PaperExitGuard` or `LiveExitGuard`),
  so no caller can forget it (#685).
- **CODEOWNERS is executable** — `operator/diff_policy.py` derives the autonomous merge-back's
  denylist from it, so a module missing from CODEOWNERS is one an agent can merge unreviewed.
  `tests/test_repo_hygiene.py` pins the integrity-critical set. The root `CODEOWNERS` is the ONLY
  CODEOWNERS file (GitHub reads one file, `.github/` first, so a second would shadow it);
  `tests/test_codeowners_parity.py` fails if GitHub's file and the runtime denylist diverge (#648).
  GitHub code-owner review is still only advisory for the sole owner/admin (see branch protection:
  `required_approving_review_count: 0`, `enforce_admins: false`).

---

## Verification

Follow [the delivery policy](agent/story-delivery.md): run focused regression or smoke checks
for the changed behavior, plus relevant lint, type and import-boundary checks. Use the full suite
for broad integration changes or when requested. Existing automated merge-back gates still apply.
Report the checks actually run; a full-suite run is not required before every small commit.

Touching `web/` (the owner dashboard, a standalone uv project)? Also
`uv run --project web pytest web/backend/tests -q` and `cd web/frontend && npm run check && npm run build`.
The root `uv.lock` is `dependency_hash` identity — never add web deps to it.

### Frozen model mechanics (version 2; reviewed-code paper execution)

The frozen descriptor can bind one portable offline price-linear model and its training
provenance (`contracts/frozen_model`, `registry/frozen_model_assets`). Explicit version-2
descriptor/boundary/planner/wire stamps select a bars-plus-model `context_v1` path; version 1
keeps its original identity and bytes. `strategies/context_inputs` composes the shared immutable
context, `live/model_context` applies the single-decision cutoff, and the cold child loads only
the bundled pin through `strategies/frozen_model`. `live/frozen_model_wire` validates the profile
and the two phases bind the exact bars snapshot and model identity. The supervisor retains risk
validation, effects and evidence recording.

On 2026-11-08 the owner explicitly approved removing the additional model-only isolation hold.
Verified model-paper intake and resolution now use the existing unsandboxed reviewed-code trust
model, including authored imports during preparation. The cold child still has process/output
bounds and a replacement environment; it is not a filesystem/network/credential sandbox and
escaped descendants are an accepted residual. Restrict this path to human-reviewed strategy code.
The waiver does not provide verified-PR admission's separate isolation attestation, change signed
live authority, relax qualification criteria, or activate services/accounts.


`backtest/model_policy` admits a fixed pre-period price-linear context pin for walk-forward and
sweep evaluation, with exact model identity retained in output and the economic ledger. It adds
no training or model grid. `registry/experimental_sessions` records actual scheduled per-tenant
paper mechanics; `experimental_qualification` binds current historical criteria plus five sessions
into a separate authenticated record. `paper qualify-experimental` does not advance stages or
mint a strict forward/live certificate. The separate capped-live connector and opt-in layered
drawdown controller are implemented; see their operating guides below.


### Configured layered account risk

`risk/layered` owns pure policy arithmetic; `registry/drawdown_store` and `drawdown_auth` own
independent durable state, immutable evidence and single-use human policy/restoration signatures
(schema v51). `execution/drawdown_cycle` performs assessment before effects, confirms cancellation,
synchronizes/reconciles fills and refreshes cash before guarded attributed limit reductions.
`drawdown_guard` separates reduced sizing from economic NAV and caps aggregate buys. The paper
and live CLI cycles share this body; direct trade-tick cannot skip a configured policy.
`risk` commands expose configuration, restoration and status. The optional risk watcher is
independent of the daily session gate and can obtain live trading capability only through existing
signature verification. These implementations do not enable a timer or account.
See [layered risk](agent/layered-risk.md) for scope and deployment obligations.


### Capped frozen-live connector (schema v52)

`registry/capped_auth`, `capped_context`, `capped_qualification` and `capped_state` bind a distinct
human signature to frozen content, the original five-session qualification, provider/account,
signed risk policy and exact capital. Matching approval, legal human lifecycle edges and allocation
share one transaction. `capped_active` supplies the row-bound mid-order revocation check.
`cli/capped_runtime` supplies data-aware verification to the live composition seam; execution
modules cannot import the data lane. The risk watcher receives that verifier explicitly.
`cli/experimental_handoff` revokes paper allocation and drains attributed paper exposure without a
new tick or kill switch. `cli/frozen_planner` is shared by paper and `cli/frozen_live`; the live
supervisor owns every effect and links the tick to its frozen invocation. Generic configured live
allocation increases require the signed capped command. No activation or deployment is implicit.
See [capped live](agent/capped-live.md) for the sequence, legacy scope and deployment obligations.
