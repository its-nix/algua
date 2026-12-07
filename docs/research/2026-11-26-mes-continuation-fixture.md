# H4 synthetic continuation experiment

The November 26 PRD §13 names Zarattini, Aziz and Barbon (2024) as its inspiration. This agent-originated fixed-band adaptation tests the hypothesis that directional demand persists after a move from the US cash open. The fixture exercises the research and submission machinery. Real MES performance, effective sample size, profitability after real costs and funded-rule survival remain unmeasured.

## Frozen recipe

- Generate 16 invented regular-length cash sessions. The January, April, July and October 10th and 11th of 2023 are train, the corresponding 2024 dates are validation. These dates and the dated contract schedules are synthetic. The generator accepts no external price files. H2 normalizes each generated export. H4 accepts complete, traded 08:30–15:00 Chicago sessions with matching research partition metadata. Each partition needs at least two dates.
- At 30, 120 and 240 minutes after the cash open, compare the closed minute with that day's opening price. A displacement of at least 10 ticks triggers a one-MES limit at the close in the direction of the move. The bracket is 20 ticks of stop risk ($25) and 30 ticks of target. H3 handles eligibility, actual fills, fees and the timed exit. Allow one unresolved proposal at a time. The daily-stop row skips every later opportunity once realized session net reaches −$25. The next session starts at zero.
- Conditional on each admitted decision, replay the same side, bracket and size at exactly the same Chicago clock time on another session. Within each partition sort dates by the hash of the seed and date and rotate by one. Each session is a control day exactly once. This measures the contribution of the entry signal conditional on the opportunities the policy took. The matched episodes do not constitute a separately executable desk. The stationary-price placebo requires both sides to lose exactly the H3 timed-exit tick and round-trip fees. Changing only control execution by one tick must fail it.
- For each base row vary each positive policy parameter individually by ±20%. Keep the clock schedule and contract size fixed. Save every evaluated policy as a separate row. In each partition at least 80% of neighbours must be profitable and median neighbour net must be at least half the base net.
- Require positive net after dropping the best 5% of sessions rounded up, positive net after dropping each calendar quarter, and positive net in at least three of four chronological session-count blocks. Fewer than four populated quarters is insufficient. Repeat on preregistered slices: cash-open-to-decision range at least 40 ticks versus narrower, positive versus negative open-to-close direction, first two slots versus last. Slice membership uses only the closed prefix. A day contributes to a slice when the row attempts an entry in it.
- Record modeled net USD in cents, matched control cents, fills and opportunities by session, including inactive dates. Count each day with fills as one session cluster and inactive dates as zero. This is a conservative grouping convention. Cross-session statistical independence has not been established. Compare admitted signed signals on the aligned train slots against the base row. Flag absolute correlation at least 0.8, including inversions. Constant signals have undefined correlation.

## Local replay

Run the B3 worker-boundary probes with a pinned local test image first. Then run:

```sh
uv run python -m scripts.examples.futures_continuation --image "$ALGUA_B3_TEST_IMAGE"
```

The trusted example builds synthetic snapshots and scores the fixed recipe. A disposable B3 research-role submission program receives one canonical row and writes it to stdout. Only the trusted receiver sees the temporary SQLite mailbox. The example retries a row, verifies exact bytes and digests on the receiving side, then removes its temporary files. The batch digest permits comparison across runs. The mailbox is a smoke fixture only. Running the example does not launch a research agent or submit a row for qualification.
