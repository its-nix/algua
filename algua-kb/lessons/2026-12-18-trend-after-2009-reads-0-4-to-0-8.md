---
type: learning
validity: provisional
owner: venture-lead
created: "2026-12-18"
updated: "2026-12-18"
sources:
  - "https://arxiv.org/abs/2607.01550"
  - "../sources/2026-12-18-new-sources/check.md"
  - "../sources/2026-12-18-new-sources/findings-mixed.md"
  - "2026-12-17-slow-broad-trend-has-the-best-record.md"
  - "../sources/2026-12-18-new-sources/findings-works.md"
  - "../sources/2026-12-18-new-sources/findings-does-not-work.md"
  - "../sources/2026-12-18-new-sources/findings-method.md"
---
# After 2009 slow trend's Sharpe reads about 0.4 to 0.8, and the fastest trend's almost nothing

**PROVISIONAL.** One outside paper, checked against its own table on 2026-12-18; not an Algua test.

## Lesson

Outside evidence for slow trend after 2009 runs from a Sharpe of about 0.4 (one plain 50-to-200-day signal
over about 100 futures, before costs) to about 0.8 (AQR's blend of three speeds after trading costs, and a
fund manager's live record). Plan near the low end until our own test says otherwise. Each figure is
uncertain by about 0.25. Faster signals lost more: in the same study the 10-to-80-day ones lost about two
thirds and the 5-to-20-day one nearly all. The markets that kept trending are mostly bonds and commodities;
none of the five funded CFD firms re-checked lists a bond and commodities are offered only in part, while
stock indexes and currencies, which they do offer, kept least.

## Evidence

Across about 100 futures, an equal-risk trend portfolio's Sharpe before and after 2009 (Kurth, Eisler, Rej
and Bouchaud, 2026, Table 1, about plus or minus 0.25 on each): a 5-to-20-day signal fell from 0.84 to 0.12,
10-to-40 from 0.83 to 0.22, 20-to-80 from 0.79 to 0.27 and 50-to-200 from 0.70 to 0.40. Split by contract
instead, large-tick contracts (mostly bonds and commodities) kept about 1.0 to 1.2 and small-tick ones
(stock indexes and currencies) fell to about 0. A research agent first read the second split as slow against
fast; the checker corrected it (`check.md`, row 5b). This adds detail to the earlier lesson
[slow broad trend has the best record](2026-12-17-slow-broad-trend-has-the-best-record.md).

## Limits

The 0.4 comes from one paper by a firm that trades trend, before costs and fees. The higher readings: AQR's
trend index in 2010-16, 0.41 after fund fees and costs and about 0.77 after trading costs only (`check.md`,
row 8b; Hurst, Ooi and Pedersen); a fund manager's live record at 0.80 and Concretum's after-publication 0.61
to 0.75 (`findings-works.md`). A plain long-bias rule at the same risk may do about as well (Huang and others,
2020, read from its abstract; in `findings-mixed.md`), so a test of this lead must beat that benchmark, not
only zero.
