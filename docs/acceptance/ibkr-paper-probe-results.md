# B1 probe results, 2026-11-26

**Paper capture is unrun for P01–P13.** All 124 episodes below are synthetic. Each of 62 variants ran once long and once short. The counts describe the modeled construction. A rejected order can fail the construction while the modeled executor passes its incident-response check.

| Card | Simulated pass | Simulated fail | Simulated inconclusive | Observation in replay |
|---|---:|---:|---:|---|
| P01 staging | 24 | 0 | 0 | Executor and Gateway interruptions at six staging points |
| P02 attachment | 2 | 0 | 0 | Held children through price crosses before the entry fill |
| P03 price exits | 10 | 0 | 0 | Price exits before GAT and competition at GAT |
| P04 outage | 4 | 0 | 0 | Recovered timer execution timestamp inside each outage |
| P05 forced close | 6 | 0 | 0 | Three close reasons and repeated requests before acknowledgement |
| P06 close races | 14 | 4 | 0 | Four rejected late joins, with no second close |
| P07 rejects and cancels | 0 | 20 | 0 | Faults on individual legs, including cancellation propagation |
| P08 ambiguity | 10 | 0 | 2 | Missing recovery history kept the slot occupied |
| P09 cutoff | 4 | 0 | 0 | Expiry and a fill racing the cancellation |
| P10 clock | 6 | 0 | 0 | Winter, summer and early-close UTC instants |
| P11 external change | 4 | 0 | 2 | External flatten or liquidation, and an unattributed working order |
| P12 halt | 0 | 2 | 0 | Exposure across the deadline, then flatten after reopening |
| P13 broken construction | 0 | 10 | 0 | Unsupported GAT/OCA, altered attachment or group, and lost stop coverage |

Run the catalog from the repository root. The JSON gives the verdict and reason for each side and variant, position path, outstanding ownership, missing observations and incident response. Exit 0 means every synthetic trace matched its expected outcome.

```sh
uv run --offline --locked python -m scripts.ibkr_probe
uv run --offline --locked python -m scripts.ibkr_probe --case P04 --side short --include-trace
```

## Capture boundary

The command above uses fixtures exclusively. The separate passive `capture_paper_session` context manager in `scripts/ibkr_probe/capture.py` accepts an existing authenticated `ib_async==2.1.0` session on its event-loop thread. The operator must independently identify the intended paper account. Capture requires the session's managed-account list to contain exactly that DU account and the intended package to name it. A disconnect ends collection for that connection. A later connection needs fresh verification and a new file.

Supply the case, variant, side, Gateway/TWS version, sanitized presets and dated order package. Use a new file in private trading-side storage. The tap records UTC receipt times, decoded order fields before the library merges them into its local cache, order and execution identities, commissions, positions, errors and snapshot-end callbacks. It forwards inbound messages to the existing handlers. It never establishes a connection, makes a broker request, transmits an order or assigns a construction pass. The project lockfile and stock runtime do not depend on ib_async.

The paper decision still needs separately authorized observations for every variant. Correlate these records with the execution journal, independent outage evidence, complete account-wide reconciliation and the dated exchange schedule before assigning any paper verdict. Production commissioning remains a separate owner gate.

Inspect a subsequent private capture offline from the repository root:

```sh
uv run --offline --locked python -m scripts.ibkr_probe.intake /path/to/capture.jsonl
```

Exit 0 means the supported tap format has a complete start/end envelope and no recorded interruption. Exit 1 covers invalid, unreadable or interrupted captures. Counts cover only the validated prefix and exclude the intended package. The source is the file's declaration. Receipt times describe arrival at the decoder. Account-scoped callbacks can concern other episodes. Status, fee, error and boundary callbacks require correlation, even when an ID matches an intended order. Neither a snapshot-end callback nor a clean end establishes session coverage. The summary omits raw payloads, paths, free text and IDs and always leaves the construction unassessed.

## Attended B1/B5 paper adapter

`algua futures ibkr-paper` opens one session to the local paper Gateway at
`127.0.0.1:4002` with client ID 71. It requires the operator to independently enroll
the intended account in `ALGUA_IBKR_PAPER_ACCOUNT`. The Gateway must identify that
exact DU account as its sole managed account. Use a dedicated paper account and one
executor. Configure Gateway master-client visibility for ID 71 and confirm account-wide
execution coverage during paper acceptance. The optional client can be supplied with
`uv run --locked --with ib_async==2.1.0 algua futures ibkr-paper --help`.

| Invocation | Effect |
|---|---|
| No action option | Reconcile account-wide positions, open and completed orders, executions and USD commissions. Return observed leg states and journal quiescence. |
| `--proposal FILE` | Consume the latest closed minute, validate all member proposals, qualify the dated MES contract, stress the account mark and journal the bracket and stage the nontransmitting P/S/L legs with a fresh readback after each send. T remains unavailable. |
| `--force-close` | Reconcile first. A confirmed one-contract position with its three resting exits can issue one journaled market close in their block-mode OCA group. |

The pinned client’s decoded open-order response omits the transmit flag. Matching
terms and stable permanent IDs can identify an order, but neither Submitted nor
PreSubmitted proves it is staged and unrouted. A missing or contradictory response,
timeout, or unqualified staging observation leaves a durable incident and the slot
occupied. Enabling T requires a qualified pre-release observation for every intended
leg on the originating paper Gateway session.

The proposal file is trusted executor input. Supply integer `con_id`, canonical MES
`symbol`, ISO dates for `expiry`, `roll_date` and `trade_date`, and explicitly zoned
`opens_at`, `closes_at` and `bar_end` from the dated exchange schedule and observed
minute. The proposal schema rejects account balances, transfers, expenses and margin.
The `replies` object maps each desk member (`primary`, `secondary`) to its literal
version-1 proposal JSON string. Each episode is the member name, a slash and the
minute end in UTC ISO format with the `+00:00` offset. Paper entry requires a separate trusted source for the enrolled USD-base account.
It must supply every source-timestamped net liquidation mark from pilot inception,
each dated session opening, and reconciled cumulative deposits, withdrawals and outside
expenses through each mark. The recorder must detect outages and certify coverage and
record counts. The adapter replays this history through B4 before applying entry stress.
The recorder and cash/expense ledger are external prerequisites. With either unavailable,
the installed command blocks new entries. A cached account summary cannot establish
intraday peaks or cash-flow history. [IBKR account summary](https://interactivebrokers.github.io/tws-api/account_summary.html)

Offline, `futures/paper_history_records.py` retains account-scoped equity and ledger
observations signed by their respective source keys. Replay verifies both signatures
again, requires contiguous paired sequences from inception, and matches each ledger's
effective cutoff to its equity mark while checking its separate publication time.
A conflicting signed observation remains in the journal and blocks replay after restart.
The result supplies observed marks only. Paper entry still requires independently
verified session openings, outage detection and terminal coverage for both sources.
An installed recorder also needs producer-only signing keys, a verifier anchor outside
executor write access, and retention independent of the executor backup.

The margin preview uses the actual one-contract parent side, limit and qualified conId.
IBKR's what-if response supplies account-wide `initMarginAfter`, `maintMarginAfter`
and `equityWithLoanAfter`. Admission stresses the smaller of eligible collateral and
marked equity against the larger requirement plus the B4 reserve. A qualified USD
account response with usable fields for the dated MES contract still needs paper
verification. [IBKR margin preview](https://interactivebrokers.github.io/tws-api/margin.html)
· [IBKR OrderState fields](https://interactivebrokers.github.io/tws-api/classIBApi_1_1OrderState.html)

The journal under `~/.algua/ibkr-paper/` owns one experimental package for the
enrolled account across invocations. Keep it through recovery. A timeout or failed
post-send readback can leave orders working. Inspect the readback and the Gateway
under attendance. There is no automatic resend or independent flatten. Missing
history, a completed order without a previously matched permanent ID, an ambiguous
execution sequence or an outstanding commission blocks reconciliation. The command
exits after each readback. Continuous monitoring and multi-episode operation remain
future B5 work.

Before a forced close, the prototype requires matching open-order and status identities,
zero filled and one remaining on each exit. S and L must report `Submitted` with an
empty `whyHeld`. Before the verified GAT instant, T must report `PreSubmitted` with
`whyHeld=time`. At or after GAT it must report `Submitted` with an empty `whyHeld`.
These are conservative fake-session acceptance cases. The actual CME paper route
must establish which status and hold signals attest eligibility. Identified echoes
that contradict journaled terms leave a durable dispute requiring attended resolution.

**Actual paper proof remains pending for all P01–P13.** The CLI contract tests use a
fake session. Separately authorized sessions must capture the real Gateway version,
presets, identity, dated conId and effective terms. Verify held children and exit
eligibility before and after the parent fill and establish server-side GAT through
an outage. Record forced-close races, child rejection, pending cancellation, delayed
fills and fees, restart and early close through terminal sibling states and a flat
position. Retain the private broker traces and independent outage timing. A successful
readback records a snapshot. It cannot establish continuous protection, a clean
paper session or readiness for live commissioning.
