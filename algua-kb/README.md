# Algua knowledge base

Start here. This folder holds what the venture knows outside its test results: charter, decisions, lessons and reviewed notes. It is also the log of what Algua learns along the way: every lesson drawn from a result, and every piece of outside research (videos, papers, blogs, live records, funded-account rules). Read the [charter](charter.md) first, then only the notes your task needs; this does not apply to idea-writing agents, which must not read this folder, because its outside research covers years Algua keeps sealed: the owner or the supervising agent turns lessons into their briefs.

**Strategy and market tests do not go here.** Every one, including failures, goes in [docs/research/](https://github.com/its-nix/algua/tree/main/docs/research) and the trial ledger ([AGENTS.md](https://github.com/its-nix/algua/blob/main/AGENTS.md) rules 4 and 13). Nothing in research, scoring or trading reads this folder.

## Where a note goes

| Folder | Holds | Template | `type` |
| --- | --- | --- | --- |
| `charter.md` | Objective, customer, offer, metrics, constraints, stop rule | – | `venture` |
| `decisions/` | One decision per file: context, choice, consequences | [decision](_templates/decision.md) | `decision` |
| `experiments/` | One operational or business trial per file: hypothesis, method, result, verdict | [experiment](_templates/observation.md) | `observation` |
| `customers/` | Segments, patterns and anonymized interview notes. None today: the owner is the only customer | [experiment](_templates/observation.md), adapted | `observation` or `reference` |
| `lessons/` | One lesson per file: what Algua learned, the evidence and its limits. Promoted from Hindsight or from a result, by PR | [lesson](_templates/learning.md) | `learning` |
| `sources/` | Outside research, one folder per round: an overview, the findings sorted by verdict, and one log per video, paper, post or episode. Captures are never edited; a later check gets a new round | – | `source` |
| `reference/` | Methodology, asset boundaries, runbooks, names of accounts | – | `reference` or `playbook` |

Create a folder with its first note. Name dated notes `YYYY-MM-DD-slug.md`.

## Rules

- Search before you write. Extend the existing note instead of adding a second one. An experiment note is finished at its verdict: a later test gets a new note.
- A note is `provisional` until a reviewed PR makes it `current`. A `current` note needs at least one entry in `sources`, and `authority` links to that PR.
- Replace a decision with a new note, and mark the old one `superseded` with `superseded-by` pointing to the new file. Never delete history.
- Link to files outside this folder with a full GitHub URL. Use Markdown links, not wikilinks.
- Never store secrets, customer records, personal data, databases, licensed market data or large datasets here.
- This repository is public: keep only public-safe text here, in the charter too. Sensitive notes go in the private company knowledgebase under `ventures/algua/`, once its [boundary document](https://github.com/its-nix/knowledgebase/blob/main/_meta/project-kb-boundary.md) allows it. Anything that identifies a private person goes in neither place.
- Outside research logs keep to short quotes and our own summaries. Transcripts, captions, video frames and paywalled text stay out.
- Before a PR that touches this folder, run the [validator](https://github.com/its-nix/os/blob/main/docs/refactor/venture-kb.md#check-it). It must report 0 errors.

## Index

Every note is `provisional` today.

- [Charter](charter.md)
- Decisions
  - [Every strategy aims for at least 2R](decisions/2026-12-17-every-strategy-at-least-two-r.md)
- Lessons, newest first
  - [Plan a strategy's live profit at about half of a clean backtest, and treat its drawdown as a floor](lessons/2026-12-18-plan-live-at-half-the-backtest.md)
  - [Funded CFD accounts fit only part of our leads: no bonds, a financing charge on long holds, and rules that void bots](lessons/2026-12-18-funded-cfd-accounts-fit-part-of-the-leads.md)
  - [After 2009 slow trend's Sharpe reads about 0.4 to 0.8, and the fastest trend's almost nothing](lessons/2026-12-18-trend-after-2009-reads-0-4-to-0-8.md)
  - [Same-day price-pattern ideas written by AI: none passed and no edge was detected](lessons/2026-12-17-same-day-pattern-ideas-do-not-pay.md)
  - [Costs decide short holds: two known same-day effects were positive before costs here and lost after](lessons/2026-12-17-costs-decide-short-holds.md)
  - [Whether fixed profit targets cut off the winners that pay is not shown](lessons/2026-12-17-fixed-targets-not-shown-to-hurt.md)
  - [Passing a funded account depends on the edge per trade; the number of trades sets how fast](lessons/2026-12-17-funded-pass-needs-edge-and-trades.md)
  - [The best live record found is slow trend across many markets, and our 8-market version may have been too narrow](lessons/2026-12-17-slow-broad-trend-has-the-best-record.md)
  - [Even one fix after the first test lets too many worthless ideas pass](lessons/2026-12-16-no-fixes-after-the-first-test.md)
- Outside research
  - [What works and what does not: outside research, round 1 (2026-12-17)](sources/2026-12-17-what-works/README.md): 79 videos, papers, live records and funded rules; 394 findings and four leads
  - [New sources: outside research, round 2 (2026-12-18)](sources/2026-12-18-new-sources/README.md): blogs, papers, funded-firm rules and podcasts; 219 findings, a check of 29 claims, and what changed for the four leads
- Experiments
  - [Paper mechanics smoke, 2026-11-09](experiments/2026-11-09-paper-mechanics-smoke.md): one verified broker round trip on the deleted stock platform
- Reference
  - [Drive assets](reference/drive-assets.md): what belongs in GitHub, Drive and the company knowledgebase
  - [Research methodology](reference/research-methodology.md): leaks no automated check can catch (stock era)
  - [Risk conventions](reference/risk-conventions.md): sizing and protection in weight space (stock era)
