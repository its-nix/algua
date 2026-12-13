# Algua operator — systemd packaging

The frozen stock research, paper, merge-back and account-risk jobs have been retired from systemd packaging. For forage, leap and the read-only monitor, see the [VPS runbook](research-vps.md).

## Install as user units (single-box, no /opt deploy)

When the repo lives in a home directory (no `/opt/algua`, no root), install the same units as
**systemd user units** with the idempotent installer:

```sh
deploy/systemd/install-user-units.sh            # render + install + daemon-reload
deploy/systemd/install-user-units.sh --dry-run  # print the rendered units, write nothing
```

For `algua-forage.{service,timer}` and `algua-leap.{service,timer}`, the installer
it renders the `/opt/algua` template to `~/.config/systemd/user/<name>`, replacing `/opt/algua`
with the actual repo root (resolved from the script's own location; a root containing whitespace
or any character outside `[A-Za-z0-9/._-]` fails closed — plain substitution can't safely render
it into a unit), dropping `EnvironmentFile=/etc/algua/algua.env` when that file is missing or
unreadable (keeping the credential-scrubbing `UnsetEnvironment=` lines), and rewriting
`WantedBy=multi-user.target` → `default.target` (timers keep `timers.target`). It preflights
`systemctl --user` reachability before writing anything, stages ALL rendered units and moves them
into place together (render failures abort before any install; the moves themselves are per-unit
atomic, not transactional across units — recovery from a mid-move failure is re-running the
idempotent installer), then runs one `systemctl --user daemon-reload` and **prints** — never
executes — the per-unit enable commands. Re-running is safe: the all-then-move install means the
live unit set is never left half-updated, and the installed units can never drift from the repo
templates for longer than one re-run. Use `loginctl enable-linger <user>` so user timers fire without an active login, and
inspect with `systemctl --user list-timers 'algua-*'` or `journalctl --user -u algua-leap.service`.

## Continuous deployment (research VPS)

`algua-deploy.timer` checks `origin/main` every 5 minutes. `deploy/scripts/algua-deploy.sh` (root)
fast-forwards `/home/algua/Projects/algua` to the newest `main` commit (first parent, up to 10
back) on which CI's `gate` job passed (CI runs on every push to `main`). A commit whose CI is still
running is skipped, so frequent merges cannot starve deploys, and a red commit is never deployed. It then runs `uv sync --frozen` as
Changes to `main` can install units as root on this host, so `main` stays protected.
Deploys are logged to `/var/lib/algua-deploy/deployed.jsonl`; a CI failure or dirty checkout fails
the unit (`systemctl --failed`). The futures idea loop merges this checkout's `HEAD` at the start
of each cycle. Units not in the list keep their host drop-ins and are installed by hand.

This deploys research code only. Paper/live releases keep the owner-reviewed artifact route
below. Whatever reaches `main` can install units as root on this host, so `main` stays protected.

Bootstrap once (later changes to these units arrive through the deploy itself):

```bash
sudo install -m 0644 deploy/systemd/algua-deploy.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now algua-deploy.timer
```

## Blind holdout judge (futures)

`algua-futures-judge.timer` runs `algua futures holdout-judge` every 15 minutes as `algua-judge`,
the only user that can read the sealed store, with no network (PRD §9.2, roadmap E1). Reviewed
candidates are queued from the research side with `algua futures holdout-submit ID` (run in the
idea loop's checkout, where the idea file lives). Full records stay private to the judge. The owner
reads pass / fail / inconclusive with `sudo cat /var/lib/algua-judge/state/owner.json`, and
everyone else gets aggregate counts with `algua futures holdout-summary`.

One-time host setup (the store copy carries the sealed years the research user must not need):

```bash
sudo useradd --system --home /var/lib/algua-judge --shell /usr/sbin/nologin algua-judge
sudo usermod -aG algua algua-judge            # traverse /home/algua to the code and mailbox
sudo install -d -o algua-judge -g algua-judge -m 0700 /var/lib/algua-judge
sudo rsync -a --chown=algua-judge:algua-judge /home/algua/algua-data/mes-store/ \
  /var/lib/algua-judge/mes-store/
sudo -u algua install -d -m 0755 /home/algua/algua-data/futures-ideas/holdout-inbox
```

Until the research store is rebuilt without the sealed years, the wall on the research side is the
loaders' sealed cutoff (`load_sessions`), not file permissions.

## Ideation engine (forage + leap)

| Unit | Schedule | Work |
|---|---|---|
| `algua-leap.timer` | Every two hours at `:30` | Intakes the owner Inbox, then generates hypotheses when its gates allow. |
| `algua-forage.timer` | Hourly at `:05` | Checks refill and refresh gates before collecting inspirations. |

Each driver uses its own nonblocking lock.
**Privileges.** Both agents launch through `.opencode/scripts/run_agent.sh`.
`ALGUA_AGENT_SANDBOX=bwrap` adds a filesystem write boundary: most host paths are read-only,
`/tmp` is private, and the worktree plus runtime-state paths remain writable. `auto` selects bwrap
when available and otherwise runs with `none`; it is not a fail-closed sandbox guarantee.
The seam does not isolate networking or hide all readable host files. The forage profile denies
the shell tool and enables web tools; leap denies web tools but allows a shell, whose networking
is not disabled. MCP uses declarative runtime configuration; there is no `FORAGE_MCP` bypass.
Leap receives a scratch registry path. Forage receives no configured registry path. Trusted
drivers accept notes and import hypotheses after the agent exits. Verify the actual sandbox mode
and deployment permissions before relying on containment.

**Inspiration notes.** Since schema v55 the notes live in the registry `inspirations` table, not in
the vault; leap renders its scratch copy with `research inspirations export`. A host upgraded from
an earlier version imports its existing vault notes ONCE with
`uv run algua research inspirations import-vault --dry-run`, then without `--dry-run` (idempotent;
statuses preserved; a differing row is reported as `conflict`, never overwritten; vault files are
left untouched).

**The vault's sources registry.** `algua-kb/inspirations/` is runtime state and git-ignored; the tracked
artifact is the SEED at `deploy/kb/inspirations/_sources.yaml`, which `install-user-units.sh` (and
`forage.sh` at startup, so a relocated `ALGUA_KNOWLEDGE_DIR` self-heals) copies to
`${ALGUA_KNOWLEDGE_DIR:-<repo>/algua-kb}/inspirations/_sources.yaml` **only when that file is absent** —
your curation and the `write-yield` stamps are never overwritten.

**Settings** (env file; see `deploy/systemd/algua.env.example`): `ALGUA_RESEARCH_RUNS_PER_DAY`,
`ALGUA_RESEARCH_HYPOTHESES_PER_RUN`, `ALGUA_IDEA_POOL_FLOOR_DAYS`, `ALGUA_IDEA_POOL_CEILING_DAYS`,
`ALGUA_IDEA_CLAIM_TTL_MINUTES`, `ALGUA_IDEA_PREVIEW_HOLD_HOURS` drive the pool-depth math
(`refill_at`/`ceiling` = `runs_per_day * hypotheses_per_run * {floor,ceiling}_days`); `LEAP_MAX_IDEAS`
bounds hypotheses per leap; `FORAGE_MAX_NOTES`/`FORAGE_SLICES` bound notes per forage run and
the category rotation width.

## Draft verified-PR admission (not activated)

The Task7 bypass-removal increment makes `paper merge-back` refuse direct publication to
`main`, including automatic revert pushes. It can adopt an **already merged** PR only after
exact-head independent review, named check-run/app identities, a trusted integrated-tree
attestation binding base/head/tree/check IDs, and explicit Task4 **authoritative strategy
execution** attestation. Authoring sandbox success is insufficient. No production attestation
or admission policy has been issued; Task4 remains unproved.

`ALGUA_MERGEBACK_ADMISSION` selects a bounded, root-controlled descriptor, never a worker
receipt. Its `merge-pr-admission/v1` fields are `repository`, `pull_request`, `head_sha`,
`base_sha`, `reviewer_ids`, `required_checks`, `checked_tree` and `isolation` (plus `schema`).
The attested execution baseline must have no subsequent changes outside the existing allowlist.
Deployment also requires an immutable reviewed operator and trusted GitHub CLI/host; a root-owned
JSON file alone establishes neither. The checked-tree attestation producer is not implemented.

Missing evidence stays operationally pending without burning queue retry budgets. Old direct-main
journals require owner recovery. A failed strict promotion remains in history with
`reviewed_revert_pending`; no automatic rollback publication occurs. A trusted autonomous merger, artifact-producing CI and reviewed-revert completion remain gaps. Current
repository CI remains manual, and this platform-delivery waiver never supplies strategy CI proof.
All new safety/recovery behavior requires human review before merge or activation.

### Draft publication phase (default off)

`ALGUA_MERGEBACK_PUBLISH_PR=1` permits the existing merge-back CLI to publish one
allowlisted candidate to `its-nix/algua`, base `main`, on `algua-research/<full-head-SHA>`.
Every unpublished commit must be linear and allowlisted, with a 128-commit cap; reverted protected
edits refuse before publication. An empty-expected ref lease is create-only CAS, never permission
to replace an existing ref. New PRs are drafts with a fixed body; worker text, claims and provider
errors are not copied into them. No strategy is imported or executed by this phase.

Strictly matched creation/reuse returns a non-authoritative `publication` observation in CLI JSON
and queue `last_result`, without writing an admission journal or consuming retry budgets. Closed
unmerged PRs, identity mismatches and races remain pending. Publication never supplies review,
CI, checked-tree or Task4 proof; the separate admission requirements above remain mandatory.

Remote refs/base can move after observations. This phase is not a base-CAS merger and assumes no
strict server checks or merge queue. Trusted immutable operator/Git/GitHub CLI/host configuration
and a separately scoped publication credential are deployment prerequisites; none is installed or
issued here. The one additive protected CLI JSON field and these new workflow semantics require
human review of this dependent draft before merge/activation; prior PR788 review does not cover it.
