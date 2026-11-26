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
