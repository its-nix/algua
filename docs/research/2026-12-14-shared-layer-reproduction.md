# Past tests reproduced on the shared data layer and scorer (2026-12-14)

**Bottom line:** the new data layer (`algua/markets`) and scorer (`algua/scoring`) give exactly the
recorded results of every past test they were pointed at: 197 recorded numbers and the panel's
content hash, none moved (133 on 2026-12-14; the trend test's 64 on 2026-12-15). Six new train
numbers for trend, first computed on 2026-12-15, are guarded the same way. "Exactly" means at the
precision each number was recorded (a t to 3 places, basis points to 2, counts exactly); the panel
is identical bit for bit. New tests can now be built on them instead of on one-off loaders.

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
| The trend test itself, both rules, on the shared scorer (added 2026-12-15) | same | 64, plus 6 new train t values | 0 |

That is 172 study numbers, 25 panel numbers (sessions, and each market's close sum, roll count and volume) and
the panel's content hash. Each number is
compared at the precision it was recorded (a t to 3 places, basis points to 2, counts
exactly); the list lives in `algua/studies/reproduce.py`.

## Trend on the shared scorer (2026-12-15)

The lab's honesty checks now live in `algua/scoring/checks.py` (Sharpe, Newey–West alpha, deflated
Sharpe, the circular-shift placebo, nearby settings, the look-ahead check and the eight-check gate),
with portfolio weights turned into returns and costs by `algua/scoring/weights.py`. The lab calls
the same functions, so there is one copy. `algua/studies/trend.py` reruns both preregistered rules on the
shared panel. Every number in the lab ledger's stored result matched: train and validation Sharpe,
alpha and alpha t, return, volatility, drawdown, positive years, the double-cost Sharpe, turnover,
exposure, all 12 neighbour Sharpes, both placebo p-values (same seeds), both deflated Sharpes and
all 16 gate checks. Both rules stay rejected.

The shared summary adds three train numbers the lab did not report. Both point the same way as the
original write-up ("the profit came from two years"):

| | `fut_tsmom_12m` | `fut_trend_1_3_12` |
|---|---|---|
| Train net t over every session | 1.49 | 0.75 |
| Train t at 2× costs | 1.01 | −0.15 |
| Train t with the 10 best sessions removed | 0.81 | −0.14 |

These are train numbers on data already examined, not a new test, so no trial is added. They are
in `reproduce.py` too, so a later change that moves them is caught.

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
- The trend reproduction keeps three lab conventions so its numbers match: the lab's own window
  (train to 2022-12-01, not the shared 2023-11-26), the session decided on the last train day and
  earned on the first validation day counted in neither window, and the deflated Sharpe at the
  244 trials the lab ledger held on 2026-12-08 (one shared ledger comes next). The lab's
  intraday and overnight modes and crypto funding stay in `algua/lab/evaluate.py`; its
  close-to-close weights, costs and statistics now run through `algua/scoring`.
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
| `trend` | the same 9 files as `daily_panel` | as above |

## Old code retired (2026-12-15)

The one-off tests and loaders that the shared layer replaced are deleted. Just before that, at commit
`c2f067f4`, every one that had a stored result on the operator Mac was run again on train and
validation data. No number changed. The 2026-12-13 tests were checked the other way: the shared studies that
replace them still give every recorded number.

| Deleted | Stored numbers | Changed | Where it lives now |
|---|---|---|---|
| `faithful_tests.py` | 38, in its write-up | 0 | `studies/auction_cycle.py`, `studies/release_days.py` |
| `orb_reproduction.py` | 28, in its write-up | 0 | `studies/opening_range.py` |
| `lab/futures_data.py` | `futures_1d` file, 3,732 × 48 | 0 (identical) | `markets/daily.panel` |
| `continuation_real.run` (H4 recipe on real MES) | 112 | 0 | rejected; git history |
| `intraday_ideas.evaluate_ideas` (3 ideas) | 141 | 0 | rejected; git history |
| `intraday_search.evaluate_search` (3 ideas) | 165 | 0 | rejected; git history |
| `overnight_ideas.py` (multi-day MES) | 1,202 | 0 | rejected; git history |
| `gold_research.py` (gold, amendment 1) | 75 | 0 | rejected; git history |

The rule descriptions, parameters and citations of the rejected ideas are in those modules'
docstrings: `git show c2f067f4:algua/futures/intraday_search.py` (and `intraday_ideas.py`,
`overnight_ideas.py`, `gold_research.py`).

Tests that guard the moved behaviour:

| Behaviour | Test |
|---|---|
| Sealed files never opened, sealed rows dropped | `test_markets.py`: `test_read_stops_at_the_cutoff_and_never_opens_later_files`, `test_read_refuses_a_cutoff_after_the_sealed_start`; `test_markets_synthetic.py`: `test_the_session_ending_on_the_sealed_date_is_dropped` |
| The idea engine's own loaders stop at the sealed start | `futures/test_continuation_real.py`: `test_the_idea_engines_loaders_never_read_past_the_sealed_start` |
| Evening bars belong to the next session | `test_markets_synthetic.py`: `test_a_session_runs_from_17_00_to_16_00_chicago_in_both_seasons` |
| Returns stay inside one contract; rolls and roll gaps flagged | `test_markets.py`: `test_front_sessions_measure_returns_within_one_contract`; `test_markets_synthetic.py`: `test_roll_with_no_incoming_close_leaves_a_gap_day` |
| Volume front and missing minutes in NQ | `test_markets_synthetic.py`: `test_nq_sessions_keep_the_volume_front_and_need_the_opening_minutes` |
| Opening range, auction cycle and release-day rules and costs | `test_rolls_and_studies.py` |
| Decision rule and coin runs | `test_scoring.py`: `test_coin_share_and_verdict` |

To rerun a test from git history, check out `c2f067f4` and use `algua futures backtest-<name>` (`backtest-orb`
and `backtest-gold` also need `--raw-dir`). These
trials stay counted: they are in the 88 prior trials or the `studies` rows of `algua/trials/ledger.csv`.
