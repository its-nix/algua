# One trial ledger for every research system (2026-12-15)

**Bottom line:** Algua has run **15,381 trials** across all its research systems, not the 244 or
309 the lab used for its multiple-testing bar. One count now covers every system
(`algua/trials`, `uv run algua trials count`), and the lab's deflated Sharpe uses it. No current
verdict changes: the lab has no strategy waiting for an exam. Its one survivor so far,
`port_slow_independent`, failed the sealed screen on 2026-12-07.

Owner decision 2026-12-14 (system review, step 3): one data layer, one scorer and one trial ledger
for any market and holding period. Rule 4: every attempt counts, and the pass bar accounts for the
number of attempts.

## What was found

| Source | Trials | Where it lived |
|---|---|---|
| Futures idea ledger: 88 hand-scored before it, 7,412 fixed-tick variants, 7,545 equal-risk settings | 15,045 | VPS `futures-ideas/ledger.db` (last write 2026-12-11) |
| Lab ledgers, union of variant ids | 323 | Mac ledger (244) and VPS ledger (309); only 230 are in both |
| Hand-run tests since 2026-12-13 (release days, ZN auction, ORB on MES and NQ, intraday momentum on 8 markets and the portfolio) | 13 | No ledger |
| **Total** | **15,381** | |

Two gaps:

- **The lab kept two ledgers that drifted apart.** The Mac copy holds the 14 trend trials from
  2026-12-08. The VPS copy holds 79 trials from a later campaign. Each machine's bar counted only
  its own copy.
- **Hand-run tests were never counted.** The four preregistered tests of 2026-12-13 and the intraday
  momentum cost check of 2026-12-14
  were written up in `docs/research`, but no ledger held them.

The 9 gold variants of 2026-12-06 are already inside the futures ledger's 88 hand-scored trials.

## What changed

- `algua/trials/ledger.csv` (in the repository, so every machine and review sees one count) holds
  a snapshot of each machine ledger and one row per hand-run study. Rows are only added.
  `lab_variants.txt` holds the union of the two lab ledgers' variant ids, so a trial on either
  machine counts once.
- `ledger.count` adds them up and also takes what the machine ledgers on this machine hold now. If
  one is ahead of the file, the higher number counts and `algua trials count` exits 1 with
  `ledger_stale` until the file catches up: a new futures snapshot row, or for the lab the listed
  `lab_unrecorded` ids added to `lab_variants.txt` with a new lab row. A snapshot lower than the
  one before it is refused, so the count can only rise.
- The lab's campaign, report and sealed judge use this count for the deflated Sharpe and every
  verdict, instead of the lab's own count. That includes the futures idea ledger when it is on the
  same machine.
- On the VPS the futures ledger is found only with the worker's setting:
  `ALGUA_FUTURES_IDEA_DIR=/home/algua/algua-data/futures-ideas algua trials count --require
  futures_ideas`. Without `--require`, a ledger not found is listed under
  `machine_ledgers_absent`, and the file's snapshot counts. The lab commands need the same setting
(`docs/research/lab.md`); their `trial_basis` says whether the futures ledger was read.
- A new hand-run study adds its row in the same change as its write-up. A reproduction of a
  recorded result adds none.

## Keeping the count current

- **`ledger_stale` (a machine ledger is ahead).** Futures: append a snapshot row with the new
  count. Lab: append the listed `lab_unrecorded` ids to `lab_variants.txt` and a lab snapshot row
  with the new length. Merge, and let the VPS pick it up, before any lab judge.
- **`ledger_behind` (a machine ledger here holds fewer trials than the file).** It is another or a
  reset copy. If it is scratch (for example a fresh one holding only the 88 prior trials), point
  `ALGUA_FUTURES_IDEA_DIR` elsewhere. If it holds real trials, add them as one `study` row
  (source `studies`, its trial count minus the 88 prior, evidence naming the copy) and move the
  copy out of the ledger path. The counts are never added automatically, because two copies may
  share trials.
- **Before a lab judge** on the VPS, `algua trials count --require futures_ideas --require lab`
  must pass with `ALGUA_FUTURES_IDEA_DIR` set (`docs/research/lab-loop.md`).
- **Append-only** is kept by review: a lower snapshot is refused by the code, but deleting a study
  row or swapping lab ids at the same length is caught only by review and the test floor.

## Limitations

- The futures snapshot is a count, not a list of ids. It is right while the futures ledger stays a
  single file on the VPS. Its worker timer is disabled today.
- The futures screen v3 bar (train t ≥ 2.70) is fixed by its calibration and does not read the
  count. Only the lab's deflated Sharpe does. Whether screen v3's bar should rise with the count
  is a separate decision.
- The ledger counts attempts that were recorded. A test run by hand and never written up is not
  counted. The rule that every result is written up (rule 13) is what closes that gap.
