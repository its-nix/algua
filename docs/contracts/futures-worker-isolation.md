# B3 futures worker boundary

The trusted dispatcher launches one disposable Linux container per request. Only the dispatcher has Docker access. Each worker receives a read-only interpreter image, the trusted startup guard, one read-only program at `/worker.py` and one read-only regular file at `/input`. The host prepares these files in private directories outside worker control. Select mount sources from trusted job configuration. Never resolve a filename supplied by a submission into a host mount.

| UID and GID | Program and authorized input | Output destination |
| --- | --- | --- |
| 31001 research | Offline backtest or submission program with a research-only partition | One bounded stdout submission to a trusted receiver |
| 31002 holdout | Installed judge with the authorized sealed input for this job | Bounded stdout to a trading-side consumer |
| 31003 strategy | Authored program with the closed-bar input for this decision | One proposal to the collector |

The judge may request a separate strategy invocation with the permitted bar prefix. Its process must never import an authored module. The trusted caller chooses a reviewed, credential-free local image by immutable ID, with no declared volumes, private files or unreviewed startup code. It owns any package selection, row staging and output routing. This component launches offline Python jobs. The existing OpenCode invocation seam continues to own agent launches.

Workers get empty stdin, a cleared environment, private process and network namespaces, zero capabilities, no privilege escalation and a read-only root. The Linux guard denies socket creation (including local sockets) and io_uring setup before executing the worker. Docker bounds CPU, memory and processes. Worker stderr is discarded and container logging is disabled. Keep the checkout, credentials, signing files, databases, backups, prior outputs, agent history and host sockets off all worker mounts.

Research writes its mailbox through stdout. After successful exit the trusted receiver atomically inserts the exact bytes under their SHA-256 digest in a private SQLite database. An identical submission is idempotent. The writer has already exited at insertion time. The input staging process must never condition future research jobs, logs or inputs on judge results or mailbox contents. The only authorized feedback is the public global simulator version. E1 owns submission semantics, judging, retention and owner-facing results.

## Proposal version 1

One UTF-8 JSON object, maximum 4096 bytes. Every proposal repeats the executor-assigned episode and approved dated contract. Unknown or duplicate fields fail validation. Entry and bracket prices are positive 32-bit signed integer counts of MES quarter-point ticks. Each tick represents 125 cents for one contract. The receiver checks stop and target direction and compares stop distance in cents against the trusted member cap. Flat omits all three prices.

```json
{"version":1,"episode":"member-7/bar-10","contract":"MESZ6","side":"long","entry_ticks":24000,"stop_ticks":23984,"target_ticks":24020}
```

`collect` returns a validated proposal or raises `WorkerBlocked`. A missing, invalid, oversized, late or failed response blocks new entries for the decision. Never substitute a prior proposal or treat a failure as a flat instruction. The entry task awaits the worker asynchronously. Schedule broker events and timed exits independently of that task and its cleanup. The B3 timer test exercises this scheduling property with a synthetic callback.

## Validation and integration

Run against a reviewed image already present in the local Linux Docker engine. It needs `/usr/bin/env`, `/usr/local/bin/python` and libseccomp.so.2. The launcher never pulls. With the local image ID in `ALGUA_B3_TEST_IMAGE`, run:

```sh
uv run pytest -q -n0 tests/futures/test_worker_boundary.py
```

Without the image setting, pytest skips the container cases. Skips cannot qualify an installation. Repeat under deployment identities with the installed image, immutable staging permissions, actual daemon security settings and private host layout before evaluating any authored strategy or sealed data. Verify that the dispatcher cannot be directed by a worker, and that research cannot access trading-side outcomes through services outside this boundary. After dispatcher or daemon interruption, reconcile orphaned workers before resuming.

H1 and H2 supply dated contracts and authorized partition inputs. B2 supplies the reviewed package and cap. B4 and B5 must allocate and consume fresh episodes durably, enforce account limits, check freshness again at admission, block the whole decision on a failed member, and retain independent exit authority across failures. Actual broker timed exits require B1 and paper qualification. This component has no broker connection or installed operator service.

## Local §20 research workspace

The trusted caller supplies a source directory, a fresh destination under a private parent
outside all repositories, and two reviewed `AllowedInput(relative, sha256)` values to
`algua.futures.research_workspace.stage_research_workspace`. Each selected file must be
nonempty and at most 64 MiB. Approve the bytes independently, including any idea text or
generated partition. Computing a digest from whatever happens to occupy a path at dispatch
time defeats this check. Staging copies just those bytes into `worker.py` and `input`.
Pass the returned pair to B3's `submit_research` only after staging succeeds. A failed
write can leave an incomplete private directory. Use a fresh destination for a retry.

This directory has no Git history or checkout metadata. On deployment, verify the installed
worker identity can read only its approved mounts and image, with no access to the source,
sibling worktrees, agent state, result stores, archive credentials or result-bearing services.
The operator must separately verify the migration inventory and private archive readback.
