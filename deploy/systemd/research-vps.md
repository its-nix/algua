# VPS research and read-only monitor operations

The VPS forage and leap services and timers were disabled and inactive on 2026-12-13.

## Installed profile

The retained ideation units are forage and leap.
Services run as `algua:algua`, HOME `/home/algua`, in `/home/algua/Projects/algua`.
They load `/home/algua/.config/algua/research.env` (owner algua, mode 0600).
PATH starts with `/usr/local/libexec/algua` for the admitted private bwrap, then the user's
`.local/bin` and `.opencode/bin`; the selected OpenCode version is 1.19.5.
Broker credential variables remain scrubbed; no auth-store or credential changes are implied.

Each job: 4 GiB physical-memory cap, zero swap, 16 GiB virtual address-space allowance,
CPU limit 1200 seconds and `TimeoutStartSec=25min`. Both share `algua-research.slice`,
which caps combined memory at 6 GiB with zero swap. Forage and leap get 15 minutes
and at most three notes or ideas, respectively.

Registry (the one research-knowledge authority): `/home/algua/Projects/algua/data/algua.db`;
retained worker evidence: `<data_dir>/research-archive/` (write-once, SHA-256 receipts);
pinned pilot data: `/home/algua/datasets/pilot-2026-11-03/data`. On 2026-12-06 the archive,
vault and inspirations migrations ran with full parity (26 cycles, 9 records, 110 notes), and
the legacy MLflow store and migrated vault notes were deleted with owner approval. The checkout
is synced without the dev group (`UV_NO_DEV=1` in `research.env`), so MLflow is not installed.
Preserve the registry, archive, retained research branches and runtime archives during
maintenance. A consistent backup is `sqlite3 algua.db ".backup <dest>"` (or Python's
`sqlite3.Connection.backup`) plus a copy of `research-archive/`; restore the database to its
original path, since cycle checkpoints bind it.

The retained list has seven **attempt references**, not seven completed cycles; the selected
fourth-cycle archive has seven evaluations. [Acceptance scope](../../docs/acceptance/2026-10-30-algua-machine-acceptance.md).

## Cadence

| Timer | UTC schedule |
|---|---|
| Forage | Hourly checks at :05, including the 03:00 refresh |
| Leap | Every two hours at :30, with Inbox intake before the depth gate |

`Persistent=true` is retained. Missed firings may catch up together; each driver's own
nonblocking lock prevents same-driver overlap, not overlap between stages. The shared slice
bounds their combined memory.

## Operate from the existing admin SSH session

Use explicit unit names.

```bash
systemctl list-timers --all algua-forage.timer algua-leap.timer
systemctl status algua-forage.service algua-leap.service --no-pager
journalctl -u algua-forage.service -u algua-leap.service -n 80 --no-pager
```
