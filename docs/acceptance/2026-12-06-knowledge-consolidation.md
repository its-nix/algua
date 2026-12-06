# Knowledge architecture consolidation (2026-12-06)

Goal: one authoritative research-knowledge source, one retrieval interface, minimal
infrastructure. This record compares the system before and after, and lists the evidence.
It grants no permission and changes no gate, risk, qualification or authorization control.

## Audit summary (before)

| knowledge | authoritative store | duplicated in | sync mechanism |
|---|---|---|---|
| hypotheses, attempts, outcomes | SQLite `ideas`, `idea_attempts` | none | none |
| evaluations | SQLite `runs` (every run) | MLflow, only with `--track` | `record_tracking` |
| gate verdicts, holdout, trial counts | SQLite `gate_evaluations`, holdout tables | none | none |
| negative results | SQLite `negative_results` | vault `experience/*.md` | auto-write on gate fail and `research log record` |
| strategy stage, metadata | SQLite `strategies` | vault `strategies/*.md` frontmatter | `sync_kb_doc` after `registry transition`/`set`, `backtest --register`, `research promote`, `paper intake`, merge-back; `doctor` failed when the vault lagged |
| strategy doc metrics | SQLite `runs` | vault RESULTS block, read from **MLflow** | `strategy doc` |
| retained worker evidence | **MLflow** `algua-research-memory` artifacts | none | MLflow client in capture, reader subprocess and cleanup check |
| sources (inspirations) | vault `inspirations/*.md` (gitignored, one copy) | none | file moves by forage/leap drivers |
| run narratives, operating records | vault `research-runs/`, `operations/` | none | none (not retrievable by agents) |
| synthesized findings | none | none | none |

Agent retrieval before research was a prompt line telling the worker to read
`algua-kb/strategies/_index.md`, which production never populated (no strategies registered).
There was no search across records and no structured findings layer.

## After

| knowledge | one authority | how it is retrieved |
|---|---|---|
| hypotheses, attempts, evaluations, gates, negative results, strategies | SQLite (unchanged tables) | `research knowledge search` / `brief`, dashboard |
| sources | SQLite `inspirations` (v55) | same; drivers export the fresh queue to the agent scratch vault |
| findings, run reports, notes | SQLite `research_findings` (v55, append-only, supersede to correct) | same; leap prompt and `dedup-check` include them |
| retained worker evidence | write-once files `<data_dir>/research-archive/<cycle>/public-evidence.json`, SHA-256 in the receipt | `research memory list/show` |

* Findings must cite typed evidence refs and state limitations; refs are validated against the
  registry. Worker findings enter only via the trusted driver as `UNVERIFIED_WORKER`, limited to
  the cycle's own scratch runs or rows that predate its claim.
* Search is SQLite FTS5/BM25 over a TEMP table built per query: no persisted index, no sync.
  Embeddings were evaluated and not added; the corpus is small and an embedding store would be a
  second index to keep consistent.
* MLflow is the optional extra `mlflow` (and in the dev group so CI keeps testing it). Only
  `--track` and the `report-experiments` skill use it. Without it `--track` reports a clear
  error in the JSON and the registry run row is still written.
* The vault is an optional export (`strategy doc`, metrics now from the registry with OOS
  columns withheld) plus reviewed documents (`principles/`, `operations/`). Nothing reads it.

## Comparison

| measure | before | after |
|---|---|---|
| runtime packages (`uv export --no-dev`) | 146 | 91 (146 with `--extra mlflow`) |
| automatic sync paths into the vault | 8 call sites + gate-fail and manual note writers + `doctor` check | 0 |
| stores holding research knowledge | SQLite, MLflow, vault | SQLite + hash-verified archive files |
| retrieval interfaces | none unified (`research log list`, `idea refuted`, `memory list`, vault files) | `research knowledge search/brief` (CLI + `/api/knowledge/search`) |
| duplicated records | negative results (SQLite + vault), strategy stage/metadata (SQLite + vault), tracked runs (SQLite + MLflow) | tracked runs only when `--track` is used deliberately |
| research-cycle dependencies | archive capture, campaign-memory reader and cleanup check imported MLflow | none import MLflow |
| code | `kb_sync.py` 55, `knowledge/metrics.py` 78, experience writer 87 lines removed | findings 314, search 191, knowledge CLI 226, vault import 165 added |

## Migration (staged, with rollback)

Run on the production host from the deployed checkout, after `uv sync`:

1. `uv run algua research memory migrate-archive --mlflow-db mlruns.db --dry-run`, then without
   `--dry-run`. Reads MLflow read-only and verifies every SHA-256 before writing.
2. `uv run algua research knowledge import-vault` (run reports, operations records, authored
   strategy prose → `research_findings`, each citing its git blob).
3. `uv run algua research inspirations import-vault` (the inspiration queue → `inspirations`).
4. Spot-check `research memory show`, `research knowledge search`, then leave `mlruns.db`,
   `mlruns.artifacts/` and `algua-kb/` untouched as the rollback copy until a later owner
   decision. Every step is idempotent; rerunning reports `already_present`.

Rollback: deploy the previous revision. It still reads its MLflow store and vault, which the
migration never modifies. The v55 tables are additive and ignored by the previous revision.

## Production outcome (2026-12-06)

PR #858 was deployed to the research host with the timers paused and a pre-v55 database backup
taken. Results matched the rehearsal: archive 26 imported (dry run 26, rerun 26 already
present, 0 failed), vault 9 imported, inspirations 110 imported, schema v55, integrity ok, all 26
retained cycles verified by `research memory show`, dashboard search answering. With owner
approval the rollback window was then closed: `mlruns.db`, `mlruns.artifacts/` and the migrated
inspiration notes were deleted from the host, the checkout was synced without the dev group
(MLflow not installed), the 26 cycles re-verified, and the eight migrated run reports were
removed from `algua-kb/research-runs/` (their text is in `research_findings`, and each finding's
`git:` ref still names the blob in history). The pre-v55 database backup is retained.

## Verification

Rehearsed on a read-only copy of production (registry, MLflow store, vault, cycle checkpoints)
in a Linux container synced with `--no-dev`, so MLflow was not installed:

| check | result |
|---|---|
| `import mlflow` | `ModuleNotFoundError` (absent, as intended) |
| migrate-archive: dry run / run / rerun | 26 would import / 26 imported / 26 already present, 0 failed |
| archive bytes vs legacy MLflow `archive_sha256` tags | 26 of 26 match |
| `research memory list`, `show` for every retained cycle | 26 attempts; 26 of 26 cycles verified against checkpoint and archive |
| `research knowledge import-vault`: run / rerun | 9 imported (8 reports, 1 operations note) / 9 already present |
| `research inspirations import-vault`: dry run / run / rerun | 110 / 110 imported / 110 already present (all 110 note files; 0 conflicts) |
| search, brief, injection-shaped query | hits across inspirations, attempts, ideas and reports; brief returns findings, failures, similar ideas and sources; FTS syntax inert |
| backup (`sqlite3` online backup + archive copy), simulated loss, restore | 26 of 26 cycles verify; findings intact |
| one archive byte changed | refused: `research memory artifact digest mismatch` |
| `backtest run --demo --track` without MLflow | result returned, registry row written, clear extra-missing error |
| schema | v55, `integrity_check` ok |

Cycle checkpoints bind the absolute authority database path, so a restore must return the
database to its original path; restoring elsewhere is refused as `checkpoint_invalid`.

Rehearsal commands: migrate-archive, `research knowledge import-vault`, `research inspirations
import-vault`, `memory list/show`, search, brief, an online-backup restore, a one-byte tamper,
and `backtest run --demo --track`, all in that container.

Automated: focused suites for findings, search, vault import, archive (including legacy import,
crash/idempotency and tamper cases), campaign memory, research-memory CLI, strategy export,
disclosure (OOS columns never exported), dashboard backend/frontend; ruff, mypy and
import-linter (31 contracts) clean.

## Escalations for the owner

* `uv.lock` changed (MLflow moved to an extra, `pyyaml` made direct), so `dependency_hash`
  changes. No strategy is live or in paper on the research host; frozen release identities are
  unaffected, but any future live approval binds the new hash.
* Production migration and the eventual deletion of `mlruns.db`, `mlruns.artifacts/` and the
  vault's migrated directories need owner confirmation.
* Making worker findings influence campaign *selection* (beyond the prompt) and any change to
  CI installation are left for owner review.
