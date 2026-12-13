# Faithful tests of documented effects: preregistration (2026-12-13)

**Why:** 857 worker ideas gave 6 screen passes and 0 exam passes, which is what luck alone
produces. A model panel ([record](2026-12-11-idea-generator-panel/)) and the owner agreed to test a
few documented effects in their published form before building more idea-generation machinery.
A pass shows the bench can pass a real effect. Failures show whether this kind of effect is weak
or dead on our data.

**What had been seen before writing this:** the three papers (summarized below, from the primary
sources) and the event dates. No result of either rule on our data. The earlier hand tests of MES
multi-day trend, overnight drift and reversal
([overnight_ideas](../../algua/futures/overnight_ideas.py)) were close to close or close to open,
never conditioned on these dates.

## Event dates

[`event_dates.csv`](../../algua/futures/event_dates.csv) has 1,147 rows from 2010-01 to 2026-11.
Every row was taken from an official page. Sources:

- **FOMC:** scheduled statements only, from the Federal Reserve's historical and calendar pages.
  Unscheduled meetings and calls are excluded.
- **CPI and Employment Situation:** BLS release archives.
- **7-, 10- and 30-year auctions:** the Treasury FiscalData auction data, plus TreasuryDirect for
  four auctions after 2026-10-22. Reopenings are included; TIPS and FRNs are not.

The 2013 and 2025 shutdown delays are recorded on their actual release dates. The October 2025 CPI
and jobs reports were never published. Checks: 8 FOMC meetings a year (7 in 2020), 12 releases
and 12 auctions of each kind a year, no weekend dates, no duplicates, payrolls on Fridays except
around holidays and shutdowns. At least 10 dates were checked against a second official page.

## Test 1: release-day premium in MES (Savor and Wilson 2013)

- **Paper:** scheduled inflation, jobs and FOMC announcement days, 1958–2009. The market earns
  11.4 bp on those days (SD 98.6 bp, t 4.41) against 1.1 bp on other days. A day with several
  releases counts once.
- **Rule:** long one MES from the previous session's close (the 14:59 CT minute) to the close of
  every trading day with a scheduled FOMC statement, CPI release or Employment Situation release.
  Back-to-back event days are held through. That gives about 31 days a year and about 62 in the
  sealed years, so the 30-trade minimum is met.
- **Simulator:** the existing daily-bar simulator in `overnight_ideas`: front contract by roll
  date, returns within one contract, rolls traded at the close, $0.60 commission plus 1 tick per
  side.
- **Expected size:** at the published size, train t is about 0.116 × √420 ≈ 2.4. The FOMC part is
  known to have weakened since 2015.

## Test 2: Treasury auction cycle in ZN (Lou, Yan and Zhang 2013)

- **Paper:** 2-, 5- and 10-year auctions, 1980–2008. Prices fall in the days before an auction and
  recover after it. For 10-year notes, the return after minus before over 5 days is 23.84 bp
  (t 1.78). It is not significant after repo costs, and later work (Fleming, Liu and Nguyen, NY Fed
  SR 1188) finds it much weaker after 2014.
- **Rule:** every 10-year auction, originals and reopenings.
  - Short one ZN from the close five ZN trading days before the auction day.
  - Turn long at the auction-day close.
  - Exit at the close five trading days after.
- **Prices:** the close is the last cash-window minute (14:59 CT) of the front contract (most
  cash-window volume) in the cross-market cache. Returns are measured within one contract.
- **Costs:** $1.50 commission and fees plus 1 tick ($15.625) per side. The flip costs two sides.
- **Trades:** 12 auctions a year with two legs each, so about 48 legs in the sealed years.
- **Expected size:** at the published size, train t is about 1.78 × √(13.4/28) ≈ 1.2, before any
  decay after 2014.

## Dropped: European-open drift (Boyarchenko, Larsen and Whelan)

The paper's own numbers rule it out as an unconditional rule. A daily long position from 02:00 to
03:00 ET has a gross Sharpe of 1.10 but −0.54 after the bid-ask spread. The same authors report the
drift at about zero for 2021–2025. Their profitable version conditions on signed closing order
imbalance, which our minute bars do not carry.

## Measurement (both tests)

- **Unit:** each day's P&L divided by one contract's notional at the prior close, so 2010 and 2024
  weigh the same.
- **t:** mean ÷ SD × √n of that daily return over every session in the window, with zero on flat
  days, the same form the exam uses.
- **Windows:** train 2010-06-06 to 2023-11-26; validation to 2024-11-26. The sealed years are never
  read; both loaders cut at 2024-11-26.
- **Reported, not decisive:**
  - gross t;
  - the 2010–2016 and 2017–2023 halves;
  - Test 1: each release type alone, non-event days, and the event-minus-other-days difference;
  - Test 2: the short leg and the long leg alone.

## Decision rule (fixed now)

Per test:

- **Clears the screen:** train t ≥ 2.70 and validation return > 0. We then extend the exam to
  multi-day holds (and ZN for Test 2) and submit the rule once, unchanged.
- **Near miss:** 1.5 ≤ train t < 2.70 and validation return > 0.
- **Fail:** anything else.

Overall:

- **Either test clears:** the bench can pass a real effect. The generator gets it as a worked
  example.
- **No test clears but at least one is a near miss:** the effect is real but too weak alone. We go
  back to the owner on combining weak strategies or the exam bar.
- **Both fail:** stop building generator support for public calendar effects.

No rule is changed after its result is seen. A coding error found after a run is fixed, rerun once
and recorded here.
