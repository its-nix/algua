# Algua knowledge base

Start here. This folder holds what the venture knows outside its test results: charter, decisions, lessons and reviewed notes. Read the [charter](charter.md) first, then only the notes your task needs.

**Strategy and market tests do not go here.** Every one, including failures, goes in [docs/research/](https://github.com/its-nix/algua/tree/main/docs/research) and the trial ledger ([AGENTS.md](https://github.com/its-nix/algua/blob/main/AGENTS.md) rules 4 and 13). Nothing in research, scoring or trading reads this folder.

## Where a note goes

| Folder | Holds | Template | `type` |
| --- | --- | --- | --- |
| `charter.md` | Objective, customer, offer, metrics, constraints, stop rule | – | `venture` |
| `decisions/` | One decision per file: context, choice, consequences | [decision](_templates/decision.md) | `decision` |
| `experiments/` | One operational or business trial per file: hypothesis, method, result, verdict | [experiment](_templates/observation.md) | `observation` |
| `customers/` | Segments, patterns and anonymized interview notes. None today: the owner is the only customer | [experiment](_templates/observation.md), adapted | `observation` or `reference` |
| `lessons/` | Lessons promoted from Hindsight by PR | [lesson](_templates/learning.md) | `learning` |
| `reference/` | Methodology, asset boundaries, runbooks, names of accounts | – | `reference` or `playbook` |

Create a folder with its first note. Name dated notes `YYYY-MM-DD-slug.md`.

## Rules

- Search before you write. Extend the existing note instead of adding a second one. An experiment note is finished at its verdict: a later test gets a new note.
- A note is `provisional` until a reviewed PR makes it `current`. A `current` note needs at least one entry in `sources`, and `authority` links to that PR.
- Replace a decision with a new note, and mark the old one `superseded` with `superseded-by` pointing to the new file. Never delete history.
- Link to files outside this folder with a full GitHub URL. Use Markdown links, not wikilinks.
- Never store secrets, customer records, personal data, databases, licensed market data or large datasets here.
- This repository is public: keep only public-safe text here, in the charter too. Sensitive notes go in the private company knowledgebase under `ventures/algua/`, once its [boundary document](https://github.com/its-nix/knowledgebase/blob/main/_meta/project-kb-boundary.md) allows it. Anything that identifies a private person goes in neither place.
- Before a PR that touches this folder, run the [validator](https://github.com/its-nix/os/blob/main/docs/refactor/venture-kb.md#check-it). It must report 0 errors.

## Index

Every note is `provisional` today.

- [Charter](charter.md)
- Experiments
  - [Paper mechanics smoke, 2026-11-09](experiments/2026-11-09-paper-mechanics-smoke.md): one verified broker round trip on the deleted stock platform
- Reference
  - [Drive assets](reference/drive-assets.md): what belongs in GitHub, Drive and the company knowledgebase
  - [Research methodology](reference/research-methodology.md): leaks no automated check can catch (stock era)
  - [Risk conventions](reference/risk-conventions.md): sizing and protection in weight space (stock era)
