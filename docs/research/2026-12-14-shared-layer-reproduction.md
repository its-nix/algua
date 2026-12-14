# Past tests reproduced on the shared data layer and scorer (2026-12-14)

**Bottom line:** the new data layer (`algua/markets`) and scorer (`algua/scoring`) give exactly the
recorded results of every past test they were pointed at: 133 recorded numbers and the panel's
content hash, none moved. "Exactly" means at the precision each number was recorded (a t to 3
places, basis points to 2, counts exactly); the panel is identical bit for bit. New
tests can now be built on them instead of on one-off loaders.

Owner decision 2026-12-14 (system review, step 3): build one data layer and one scorer for any
market and holding period, and prove it by reproducing past tests before testing anything new.

## What was checked

Run: `uv run algua study reproduce --raw-dir ~/algua-data` on the owner's Mac. Each study reads only
what the original test read (train and validation; the sealed years from 2024-11-26 are refused by
the reader), so nothing new was learned and no trial was added to any ledger.

| Study | Original | Numbers checked | Moved |
|---|---|---|---|
| Intraday momentum, 8 markets and the equal-risk portfolio | [2026-12-14 cost check](2026-12-14-intraday-momentum-cost-check.md) | 42 | 0 |
| ZN Treasury auction cycle | [2026-12-13 faithful tests](2026-12-13-faithful-tests-preregistration.md), test 2 | 18 | 0 |
| Release-day premium in MES | same, test 1 | 20 | 0 |
| Opening-range breakout, MES and NQ (incl. 200 random-direction runs each) | [2026-12-13 ORB](2026-12-13-orb-reproduction-preregistration.md) | 28 | 0 |
| The 8-market daily panel the trend test was scored on | [2026-12-08 trend](2026-12-08-futures-trend-preregistration.md) | 25 and the content hash | 0 (bit-identical) |

That is 108 study numbers, 25 panel numbers (sessions, and each market's close sum, roll count and volume) and
the panel's content hash. Each number is
compared at the precision it was recorded (a t to 3 places, basis points to 2, counts
exactly); the list lives in `algua/studies/reproduce.py`.

## What it took

Two facts the old loaders encoded implicitly had to be made explicit before the numbers matched:

- **The CME equity roll moved in 2022.** Index futures rolled eight days before expiry until the
  March 2022 contract and on the Monday of expiry week from June 2022 (as the MES reference rolls in
  `docs/contracts/` record). With the old rule only, the release-day test showed 46 roll gaps instead
  of 36 and train t 0.576 instead of 0.577.
- **The gold folder holds other exports.** A quote file and a micro-gold file sit next to the GC
  files, so the reader matches each market's own export name rather than every CSV.

## Limitations

- The momentum diagnostic enters at the same print its signal uses and picks the front contract
  with volume through the close, as the original did; new studies must act on the next bar.
- The panel hash is over raw float bytes and nanosecond timestamps, so it holds only for the
  libraries of this run (pandas 2.3.3, numpy 2.4.6, pyarrow 23.0.1, Darwin arm64; `PANEL_PLATFORM`
  in `reproduce.py`). Elsewhere it is reported as not comparable, and the 25 panel numbers carry
  the check.
- `views.previous` is a contract's previous day *with a price*, which can be weeks back if a
  contract stops and restarts. The reproduced studies take it as the original tests did, without a
  date check; new studies that need yesterday's price must check the date.
- Every run re-reads and re-hashes each market's files (about a minute and a half for all five
  studies); this is deliberate, so a changed file can never be served from a cache.
- The trend result itself still comes from the lab's scorer. The data under it is proven identical;
  the lab's placebo, deflated-Sharpe, alpha and plateau checks move into `algua/scoring` next, and
  the trend numbers will then be checked the same way.
- Two S&P switch rules remain (calendar day for the minute tests, session label for the daily
  panel), each matching the test it reproduces.
- The reproduction needs the owned Databento files, which never enter the repo, so CI runs only the
  synthetic tests; the full check is `tests/test_study_reproduce.py` with `ALGUA_RAW_DIR` set.

## Data fingerprints of this run

SHA-256 over the list of files read (first 16 hex digits). A later run that moves a number with the
same fingerprints means the code changed; a different fingerprint means the data did.

| Study | Data | Fingerprint |
|---|---|---|
| `intraday_momentum` | MNQ | `59d2f27cb7cc1893` |
| `intraday_momentum` | ZN | `809c43f1e6fa4a2b` |
| `intraday_momentum` | 6E | `922c33a8792af7c5` |
| `intraday_momentum` | 6J | `b2aa90a20c3bc321` |
| `intraday_momentum` | CL | `6bcfed1ce67c1adb` |
| `intraday_momentum` | NG | `56f8123df462f2ed` |
| `intraday_momentum` | GC | `ceed1caa14cf553d` |
| `intraday_momentum` | HG | `e9a3e3b1a6ce58f7` |
| `auction_cycle` | ZN | `cd3e8f081b035f14` |
| `release_days` | ES | `ece6de3082ed1635` |
| `release_days` | MES | `e493a71132edcda8` |
| `opening_range` | ES | `ece6de3082ed1635` |
| `opening_range` | MES | `e493a71132edcda8` |
| `opening_range` | NQ | `1bae8b51ee7eeeeb` |
| `daily_panel` | ES | `ece6de3082ed1635` |
| `daily_panel` | MES | `e493a71132edcda8` |
| `daily_panel` | GC | `eb2d43e5d2be36fe` |
| `daily_panel` | CL | `27cfc3b5fd59c8bd` |
| `daily_panel` | NG | `f821665146085c19` |
| `daily_panel` | 6E | `bdf27e5ef739ff44` |
| `daily_panel` | 6J | `071253d6aa90ee71` |
| `daily_panel` | ZN | `cd3e8f081b035f14` |
| `daily_panel` | HG | `389126c7302928c2` |
