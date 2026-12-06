# Knowledge base

This directory holds algua's **reviewed documents** (methodology principles, operating records)
and an **optional Obsidian export** of strategy notes. It is not the research knowledge store.

> **Where research knowledge lives.** Hypotheses, attempts, evaluations, gate verdicts, negative
> results, sources and synthesized findings are SQLite registry rows. Search them with
> `uv run algua research knowledge search "<terms>"` or `research knowledge brief --idea ID`, or
> in the dashboard's Research screen. Record a finding with `research knowledge finding add`
> (evidence references and limitations are required). Nothing in research, gating or trading
> reads this directory, and no command writes it implicitly. The one-shot
> `research knowledge import-vault` migrated the unique notes (run reports, operations records,
> authored strategy prose) into `research_findings`, each citing the git blob it came from;
> `research inspirations import-vault` moved the inspiration queue into the registry.

The "graph" you see in Obsidian is **emergent** — it's drawn from the `[[wikilinks]]` between
notes. There's no graph database and no graph-rendering code; Obsidian renders it for free.
Because links resolve across the whole vault, a note in one domain can link straight to a note
in another, and they connect in a single graph.

## Cross-platform asset links

See [Drive assets and source-of-truth boundary](drive-assets.md) for the Algua Drive folder, the private [Nix company KB](https://github.com/its-nix/knowledgebase/blob/main/START-HERE.md) and the safe handoff rules. This map is hand-maintained; it does not alter generated strategy notes or the Obsidian graph.

## Domains

The vault is organised by domain. Each domain is a subdirectory:

- **`strategies/`** — optional export: one note per strategy plus family hubs, written only by
  `strategy doc` (see below).
- **`principles/`** — hand-authored methodology / standards notes (no tooling behind them, unlike
  `strategies/`). Start with `principles/research-methodology.md` — the data-science judgment layer
  above the code walls.
- **`operations/`** — dated operational records worth keeping after the code that produced them
  is gone (e.g. `operations/paper-mechanics-smoke-2026-11-09.md`).

`inspirations/` (git-ignored) holds only the forage sources registry `_sources.yaml`; inspiration
notes themselves live in the registry `inspirations` table (`uv run algua research inspirations
list`), not in the vault.

Future domains (research reports, a news field, pivot/decision logs, …) get their own
subdirectory when they have real content and tooling behind them — we don't pre-create empty
folders.

## The `strategies/` domain

An optional export for browsing in Obsidian:

- `uv run algua strategy doc [<name> | --all]` creates missing notes and family hubs and
  regenerates the **synced** blocks in each note (lifecycle stage, metadata and the latest
  public run metrics, all read from the registry; holdout metrics are never exported) between
  `<!-- ALGUA:RESULTS -->` / `<!-- ALGUA:MEMBERS -->` markers. Everything outside those markers
  is hand-authored prose and is never touched. A family hub's `MEMBERS` block is a true MOC — a
  stage-grouped roster of `[[member]]` wikilinks, not a count string — so you can click straight
  into members.
- The **generated** roll-ups (don't edit by hand): `strategies/_index.md` is a small **router**
  that links to the per-axis pages — `_by-stage.md` (by lifecycle stage), `_by-date.md` (by created
  month) and `_families.md` (by thesis family). The router stays bounded as the vault grows.

The export can lag the registry; that is expected. `doctor` does not check it.

The vault root is configurable via `ALGUA_KNOWLEDGE_DIR` (defaults to `kb`).
