# Offline MES minute history

Import a local, uncompressed Databento GLBX.MDP3 CSV for **one outright quarterly MES
contract** at a time. Select the OHLCV-1m schema, mapped raw symbols, decimal prices and
ISO timestamps when preparing the export. The command reads local files and needs no
vendor credentials.

```sh
uv run algua data import-mes-history --file MESZ6.csv \
  --contract-month 2026-12 --as-of 2026-11-26T00:00:00Z
```

Supply the source availability time with an explicit offset. It must be at or after the
close of the last input minute. The required CSV columns, in any order, are shown here
with one synthetic row.

```csv
ts_event,rtype,publisher_id,instrument_id,open,high,low,close,volume,symbol
2026-11-25T15:30:00Z,33,1,123,6010.00,6010.50,6009.75,6010.25,17,MESZ6
```

The importer checks record type, publisher, a single instrument ID and the dated symbol
against the supplied delivery month. The stored symbol includes the four-digit delivery
year (here `MESZ2026`). Bar labels are UTC minute starts. Gaps remain absent. Prices are
raw index points in quarter-point increments, volume counts contracts, and `adj_close`
equals `close`. For raw range reads, use a pinned `StoreBackedProvider`, the dated symbol, timeframe
`1m` and a half-open UTC window. For decisions, pass the pinned provider, dated contract, start and timezone-aware decision time
to `algua.futures.prices.read_decision_bars`. The 15:30 UTC bar first becomes eligible at 15:31 UTC.
See the [vendor field definitions](https://databento.com/docs/schemas/ohlcv).

The JSON result identifies the bars snapshot. Its source metadata records the input
snapshot ID, exact CSV SHA-256, normalization version, instrument ID and delivery month.
Use `algua data inspect --snapshot-id ID` for either record and `algua data verify`
for stored payload checks. Reimporting identical bytes with the same declarations is
idempotent. A byte-level export revision creates a distinct pin even if prices agree.

This ingestion slice validates file contents. Real-export acceptance, exchange session
and roll selection, exact expiry and IBKR conId mapping, and an overlapping-day
Databento/IBKR comparison remain separate gates before paper operation.

## Pre-purchase coverage and cost

The Stage 0 command prices a private CSV with one row per required exchange session.
PRD §§8–9 specify dated MES minute bars, a $200 history ceiling, train and validation
history, and the latest two years sealed. The baseline leaves the first research date,
validation split and fixed holdout endpoints to be supplied. Freeze those exchange-date
boundaries and reconcile the file against the intended CME session and roll calendar
before interpreting its total as the desk's quote. The command prices exactly the rows
supplied. An omitted session adds nothing to the total.

Use this header. The sample is one documented fixture session for a smoke check.

```csv
trade_date,opens_at,closes_at,symbol,expiry,roll_date,raw_symbol
2026-03-16,2026-03-15T17:00:00-05:00,2026-03-16T16:00:00-05:00,MESM2026,2026-06-18,2026-06-15,MESM6
```

Supply the account's historical API key through the private environment variable
`DATABENTO_API_KEY`. Run from the repository with the complete private session CSV.

```sh
uv run algua data quote-mes-history --sessions "$MES_SESSIONS_CSV"
```

On macOS use the same quote function through its standalone entry point. The installed
operator CLI requires Linux process-containment primitives.

```sh
uv run python -m algua.futures.history_quote "$MES_SESSIONS_CSV"
```

Each session queries the raw outright in GLBX.MDP3 for `ohlcv-1m` over its exact
half-open UTC interval. The response records the exchange date, importer delivery month,
vendor parameters, estimated records and estimated USD. A vendor warning, zero count or failed request
prevents a total. A successful run reports the timestamp, summed estimate and comparison
with $200. Keep the output privately. Payment requires separate owner approval.

Positive counts show vendor-reported activity. Minute-level gaps and cross-feed agreement
require subsequent data checks. Both counts and prices may be overstated for endpoints
off ten-minute boundaries. The price reflects the account plan and billing depends on
bytes delivered. [Databento record counts](https://databento.com/docs/api-historical/metadata/metadata-get-record-count)
and [cost estimates](https://databento.com/docs/api-historical/metadata/metadata-get-cost).
