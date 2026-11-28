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

The Stage 0 command prices a private CSV with one row per required tradable interval.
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

The seven-column format continues to accept one ordinary session per trade date.
For split dates, add an eighth column named `source`. In this format every row
needs a nonblank citation identifying the dated schedule and product row. Repeat
the exchange trade date, canonical symbol, expiry, roll date and exact raw symbol
for each open interval. Each interval must be positive, at most 24 hours long,
and have minute-aligned endpoints with explicit offsets. The last interval must
end on the Chicago trade date. Rows may arrive out of order. Touching endpoints
are valid. Duplicate or overlapping intervals anywhere in the file fail before
any metadata request. The private JSON retains each interval and its citation.
The reader validates the manifest structure. The operator verifies the citation
and completeness of the intervals.

Supply the account's historical API key through the private environment variable
`DATABENTO_API_KEY`. Run from the repository with the complete private session CSV.

```sh
uv run algua data quote-mes-history --sessions "$MES_SESSIONS_CSV"
```

The quote also has a standalone entry point.

```sh
uv run python -m algua.futures.history_quote "$MES_SESSIONS_CSV"
```

Each row queries the raw outright in GLBX.MDP3 for `ohlcv-1m` over its exact
half-open UTC interval. The response records the exchange date, importer delivery month,
vendor parameters, estimated records and estimated USD. A vendor warning, zero count or failed request
prevents a total. A successful run reports the timestamp, summed estimate and comparison
with $200. Keep the output privately. Payment requires separate owner approval.

Positive counts show vendor-reported activity. Minute-level gaps and cross-feed agreement
require subsequent data checks. Both counts and prices may be overstated for endpoints
off ten-minute boundaries. The price reflects the account plan and billing depends on
bytes delivered. [Databento record counts](https://databento.com/docs/api-historical/metadata/metadata-get-record-count)
and [cost estimates](https://databento.com/docs/api-historical/metadata/metadata-get-cost).

## Proposed acquisition freeze of 2026-11-26

For the H2 quote at roadmap revision `82781dc`, request GLBX.MDP3 OHLCV-1m for one
dated outright per CME Globex trade date. Use the entire scheduled session. The
15:00 CT desk deadline is an execution control. The following proposed boundaries
were fixed from the calendar before inspecting prices, returns, volumes or test results.
As-of is 2026-11-26 00:00 America/Chicago (06:00 UTC). Assign by exchange trade
date even when trading opens on the preceding civil day.

| Partition | First eligible date (inclusive) | End date (exclusive) |
| --- | --- | --- |
| Train | 2019-05-06 | 2023-11-26 |
| Validation | 2023-11-26 | 2024-11-26 |
| Sealed | 2024-11-26 | 2026-11-26 |

Three proposal assumptions fill the PRD's open choices. Start at MES inception,
reserve the final pre-seal calendar year for validation, and exclude the as-of
civil day in full. The Sunday validation boundary creates no Sunday trade-date row.
The sealed interval spans exactly two calendar years (730 civil dates). Its last
eligible label is November 25. Keep both endpoints fixed even if references are
missing or the $200 ceiling is exceeded. These intervals specify eligibility;
session counts require the reconciled exchange calendar. CME confirms trading
began Sunday May 5 for Monday May 6, 2019, with June 2019 the nearest listed MES
outright. Reject earlier dates, including any ES proxy.
[CME launch notice](https://www.cmegroup.com/notices/ser/2019/04/SER-8360.html) ·
[CME initial maturities and hours](https://www.cmegroup.com/notices/clearing/2019/04/Chadv19-118R.pdf)

### Reference dates established for this proposal

Adopt CME's customary lead month at session open, as in the desk fixture. Each
switch date below is the **first ineligible trade date of the outgoing contract**.
Use the incoming contract's own expiry and next roll date on its CSV row. Selection
uses a dated convention independent of volume. CME explicitly changed MES from the
older Thursday procedure to Monday starting with MESM2022 → MESU2022 on June 13,
2022 (June 9 was the superseded date). March 2022 was the final old-procedure roll.
[CME MES procedure change](https://www.cmegroup.com/notices/electronic-trading/2022/03/20220328.html)

| Outgoing → incoming canonical outright | Switch trade date | Outgoing expiry |
| --- | --- | --- |
| MESH2025 → MESM2025 | 2025-03-17 | 2025-03-21 |
| MESM2025 → MESU2025 | 2025-06-16 | 2025-06-20 |
| MESU2025 → MESZ2025 | 2025-09-15 | 2025-09-19 |
| MESZ2025 → MESH2026 | 2025-12-15 | 2025-12-19 |
| MESH2026 → MESM2026 | 2026-03-16 | 2026-03-20 |
| MESM2026 → MESU2026 | 2026-06-15 | 2026-06-18 |
| MESU2026 → MESZ2026 | 2026-09-14 | 2026-09-18 |
| MESZ2026 → MESH2027 | 2026-12-14 | 2026-12-18 |

The [2025–2026 roll and expiry CSV](contracts/mes-rolls-2025-2026.csv) records these rows.
The dates come from the U.S. indexes columns. The final line supplies the selected
November contract's reference fields only. Its switch is outside acquisition.
[CME expiration and roll table](https://www.cmegroup.com/trading/equity-index/rolldates.html)

At launch the regular Globex envelope ran from 17:00 CT to 16:00 CT with a
15:15–15:30 halt. CME removed that halt effective trade date June 28, 2021.
On January 9, 2025, the U.S. equity session closed at **08:30 CT (14:30 UTC)**,
then reopened that evening for January 10. In 2026 the Thanksgiving schedule
assigns orders following Wednesday November 25 pre-open to **Friday November 27**.
Exclude that session even though its first evening precedes the as-of instant.
[CME launch hours](https://www.cmegroup.com/notices/clearing/2019/04/Chadv19-118R.pdf) ·
[CME halt removal](https://www.cmegroup.com/notices/electronic-trading/2021/06/20210621.html) ·
[CME special close](https://www.cmegroup.com/trading-hours/files/day-of-mourning-january-9-2024.pdf) ·
[CME Globex holiday notes](https://www.cmegroup.com/trading-hours.html)

### Historical MES contract references

The [2019–2024 roll and expiry CSV](contracts/mes-rolls-2019-2024.csv) supplies the
23 earlier quarterly deliveries. Start with MESM2019 on May 6, 2019. On each
`roll_date`, select `incoming_symbol` at session open and take the expiry and
next roll from that contract's row. Continue with the 2025–2026 table above.
For example, the first sealed trade date, November 26, 2024, uses MESZ2024.
December 16 switches to MESH2025, four days before MESZ2024 expires.

**Evidence for each date.** The CSV distinguishes an explicitly dated CME notice
(`cme_notice`, June 2022) from a scheduled date calculated under a published
exchange rule (`cme_rule`). Read the MES row of the March 2022 procedure notice:
through March 2022 the switch falls eight calendar days before the quarterly
Friday, and from June 2022 it falls on the Monday of expiration week. Exhibit 1
of the launch report gives the quarterly cycle, initial maturities and last
trading day. Rule 35302.G ties termination to final settlement determination,
and 35303.A moves a scheduled determination to the preceding eligible business
day if the index will not be published on the third Friday.
[CME procedure notice](https://www.cmegroup.com/notices/electronic-trading/2022/03/20220328.html) ·
[CME launch specifications](https://www.cmegroup.com/notices/ser/2019/04/SER-8360.pdf) ·
[CME Chapter 353](https://www.cmegroup.com/content/dam/cmegroup/rulebook/CME/IV/350/353/353.pdf)

**Holiday check.** None of the 23 switches or quarterly Fridays coincides
with a scheduled closure in the applicable NYSE Group calendar. Nasdaq also
explicitly kept June 18, 2021 open when Juneteenth became a federal holiday.
The observed holidays in 2022, 2023 and 2024 were June 20, 19 and 19
respectively. None requires shifting an MES expiry in these rows.
The broker's December 2024 last-trading-day notice separately identifies
CME / MES / 2412 and December 20. These references establish the scheduled
dates. Actual Globex session intervals still require the exchange session ledger.
[NYSE 2019–2021](https://ir.theice.com/press/news-details/2018/NYSE-Group-Announces-2019-2020-and-2021-Holiday-and-Early-Closings-Calendar/default.aspx) ·
[NYSE 2022–2024](https://ir.theice.com/press/news-details/2021/NYSE-Group-Announces-2022-2023-and-2024-Holiday-and-Early-Closings-Calendar/default.aspx) ·
[Nasdaq June 2021 notice](https://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2021-45) ·
[SSIF December 2024 MES row](https://www.ssif.com.hk/upload/last_trade_date_20241121.pdf)

### Databento identity evidence and read-only lookup

The [dated observations CSV](contracts/mes-symbol-observations.csv) contains
two point observations. Databento's futures introduction gives the MESU3
definition, instrument 2922, on August 15, 2023. Its liquid-instruments example
filters to outright futures and prints the MES product row, MESH5, instrument
42005347, for March 7, 2025. Each source URL travels with its observation.
On November 28 the private resolver responses verified the effective raw symbol and instrument ID on every UTC date in all 31 quoted delivery windows, including roll overlap. Both public point observations matched. Intake checked the mapping against all 294 intervals in the current session ledger.

Use Databento's free `Historical.symbology.resolve` with an existing historical
API key. The two metadata calls below discover the calendar front's instrument
IDs and resolve each ID to the publisher's dated raw spelling. The UTC range
includes the Sunday opening of the launch session and stops after the final
eligible November 25 session. Run in a private environment with the Databento
Python client and retain both responses outside the repository.
[Free resolution and allowed type pairs](https://databento.com/docs/conventions/symbology) ·
[Resolver parameters and response](https://databento.com/docs/api-historical/symbology/symbology-resolve)

```python
import os
import databento as db

resolve = db.Historical(os.environ["DATABENTO_API_KEY"]).symbology.resolve
window = dict(dataset="GLBX.MDP3", start_date="2019-05-05", end_date="2026-11-26")
front = resolve(**window, symbols=["MES.c.0"], stype_in="continuous",
                stype_out="instrument_id")
ids = sorted({item["s"] for item in front["result"]["MES.c.0"]})
raw = resolve(**window, symbols=ids, stype_in="instrument_id", stype_out="raw_symbol")
```

For each quarterly delivery, match the dated calendar-front ID to an outright
MES raw spelling with the matching month and year on an overlapping date.
Calendar-front intervals serve only to identify the contract. For the desk's
earlier lead-month switch, use the ID-to-raw response's own UTC intervals
(`d0` inclusive, `d1` exclusive). Retain the ID, exact spelling and interval
for every segment. Check `partial`, `not_found` and both sets of intervals;
an expired ID can resolve over only part of the requested years. Require
one unambiguous mapping covering each required session instant, including
the preceding UTC date when applicable. Hold uncovered segments, reused IDs
with conflicting identities, and unresolved deliveries out of the manifest.
Use the two published observations as independent spot checks.

#### Offline intake of the saved responses

Save the unmodified `front` and `raw` response objects as JSON files in an
owner-only directory outside the checkout. Retain both originals there. Once
saved, intake requires only local files. For example, from the repository:

```sh
uv run algua data intake-mes-crosswalk \
  --front "$PRIVATE/front.json" --raw "$PRIVATE/raw.json" \
  --sessions docs/mes-calendar/intervals.csv --output "$PRIVATE/crosswalk.json"
```

The equivalent standalone command is
`uv run python -m algua.futures.history_crosswalk "$PRIVATE/front.json" "$PRIVATE/raw.json" docs/mes-calendar/intervals.csv "$PRIVATE/crosswalk.json"`.

The private output records the exact raw spelling, instrument ID, canonical symbol,
delivery month and half-open UTC dates for every raw segment, plus SHA-256 digests
of the two responses and the session ledger. The command creates a new owner-only
file after all checks pass. Stdout reports counts and the SHA-256 of the verified output. Instrument IDs listed in
`partial` may pass when their intervals cover the required dates. Both published
observations must agree. An unresolved ID, overlapping identity or uncovered
required UTC date fails the intake.

The ledger needs offset-bearing `opens_at` and `closes_at` and their CME
`trade_date`, with at least one selected session for each of the 31 deliveries.
The frozen roll schedule selects the outright for every interval carrying that
label. The checked-in ledger covers only its sourced intervals. Re-run with the
reconciled ledger and a new output path before preparing the purchase manifest.

#### Prepare an interval-only quote manifest offline

Keep the `crosswalk_sha256` from the successful intake separately. For a previously
verified file, use its independently retained digest, or repeat intake from the
original responses into a fresh path to obtain the digest. With the exact ledger
used at intake, run:

```sh
uv run algua data prepare-mes-quote-manifest \
  --crosswalk "$PRIVATE/crosswalk.json" --crosswalk-sha256 "$VERIFIED_SHA256" \
  --sessions docs/mes-calendar/intervals.csv --output "$PRIVATE/quote.csv"
```

This creates an owner-only CSV at a new path. It preserves the ledger citation
and each matching interval. A resolver boundary inside an interval creates two
rows meeting at midnight UTC, both carrying the original exchange trade date.
The file goes directly into `quote-mes-history --sessions` when an account quote
is authorized. Its `coverage` is `supplied_intervals_only`. The quote's
`estimated_usd` and `within_200_usd` apply to those rows. The full-window
`frozen_window_estimated_usd` stays null because intake verifies identities
and intervals but does not establish calendar completeness.

**Redistribution.** The repository contains original calendar calculations,
citations and individual facts from public documentation. Public access to
the linked materials supplies no blanket license to republish their tables.
Keep vendor responses, exchange definition files and licensed extracts private
unless the rights holder permits redistribution. No open-licensed bulk MES
crosswalk was established. [Databento licensing guidance](https://databento.com/blog/introduction-market-data-licensing)

### Missing inputs for a full frozen-window quote

- **Session ledger, May 2019 through November 2026.** The [partial quote calendar](mes-calendar/README.md) records sourced matching intervals, split trade dates and the remaining gaps by partition. Reconcile every date in
  each partition to a CME Globex MES or applicable U.S. equity-index schedule:
  closed, or exchange trade date plus each matching interval, open, halt, reopen
  and final close in Chicago time. Include holiday carryovers, early closes,
  one-off notices and effective rule changes. Convert each endpoint to UTC with
  its dated offset. The public hours page and individual notices checked here do
  not establish exhaustive historical exceptions. A settlement-time calendar or
  a weekday expansion cannot fill a gap. CME also changed Friday holiday trade-date
  assignment effective June 19, 2026.
  [CME hours](https://www.cmegroup.com/trading-hours.html) ·
  [CME trade-date change](https://www.cmegroup.com/notices/electronic-trading/2026/06/20260608.html)
- **Newly sourced sessions.** Reuse the original private resolver responses and rerun intake against the expanded ledger. The crosswalk digest binds the exact ledger supplied.

### Historical split trade date

CME’s 2023 Thanksgiving schedule, Equities row, assigns two matching intervals
to Friday, November 24. In Chicago time the first ran from Wednesday at 17:00
until Thursday at noon. The second ran from Thursday at 17:00 until Friday at
12:15. The elapsed span was 43 hours 15 minutes, including a five-hour halt.
A single envelope would include the halt, and the original reader also rejected
the Thursday endpoint under Friday’s label. Use one sourced row per matching
interval. The advisory is an asset-class overview. A purchase manifest still
requires confirmation of MES applicability and the dated raw outright.
[CME Thanksgiving 2023 schedule, Equities row and status legend](https://www.cmegroup.com/trading-hours/files/thanksgiving-day-2023.pdf)

Share public reference links and independently written findings. Verify explicit
redistribution rights before including source files or extracts. Keep licensed
market data, instrument-definition exports, private manifests and account quotes
private. [CME website terms](https://www.cmegroup.com/tools-information/cme-website-terms-of-use.html)

The private quarterly-window estimate includes roll overlap. The exact-session calendar remains incomplete. Emit a private
full-window CSV only after the dated sources cover all three partitions, exactly one eligible
contract is assigned per trade date, and every required interval is representable.

### Historical retention and replay

Databento’s published standard User Agreement §9.1 ties the term to an active,
paid-up account, subject to any applicable signed variation. Section 1.5 also
subjects use to the publisher’s terms. Section 9.3 ends the right to use
third-party data when the agreement terminates. The owner will keep the account active and in good standing for private
backtesting. Post-closure replay is outside the acquisition scope.
CME’s June 2026 Information License Agreement §§5.7–5.8 generally requires
purging affected information on termination, with limited exceptions. The
account-specific agreements determine which CME terms apply. A compliance
archive alone would not establish ongoing backtest rights.
[Databento User Agreement](https://databento.com/legal/04-00-00-user-agreement.html)
· [CME Information License Agreement](https://www.cmegroup.com/market-data/files/information-license-agreement-june-2026.pdf)

For the purchased files, once acquisition is authorized, compare the unique
UTC minute starts by dated instrument against the private interval counts.
Flag missing, duplicate and outside-session records separately. Databento
emits OHLCV bars for intervals with trades. Classify an absent minute using
schedule and data-quality evidence; leave its cause unknown if evidence is
insufficient. Preserve each gap in replay and avoid fabricating a price or
counting it as a zero-return observation.
[Databento OHLCV schema](https://databento.com/docs/schemas/ohlcv)

On November 28, free record-count queries for all 294 sourced intervals on
218 trade dates reported 332,684 OHLCV records across 334,410 scheduled
minutes. All intervals had records. Counts matched scheduled minutes in 221
intervals and fell short in 73. The difference of 1,726 requires timestamp-level
inspection after acquisition. Full-window dataset-condition metadata also
flagged 22 UTC dates as degraded across GLBX.MDP3; instrument-specific impact
requires separate evidence. Private receipts retain the per-interval counts
and dates for comparison with the eventual files.
