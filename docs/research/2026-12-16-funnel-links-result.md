# Unexpected links: what the search and its scrambled run gave

Rules: [preregistration](2026-12-16-funnel-links-preregistration.md), committed before either run. Commands:
`algua funnel links` and `algua funnel fake-links`, on the research panel (2010-06 to 2023-11; the search itself uses
2010 to 2018 only).

## The search
8,400 links compared (fact x market x moment x horizon). Counted per fact, market and moment, at the best horizon:

| Strength (t) at least | Real | By luck (mean of 100 scrambles) |
|---|---|---|
| 3.0 | 241 | 19.9 |
| 3.5 | 152 | 3.8 |
| 4.0 | 102 | 0.6 |
| 4.5 | 67 | 0.2 |
| 5.0 | 49 | 0.1 |

The strongest is 7.6; by luck the strongest is 3.9 in the median scramble and 4.7 at the 95th percentile.

- **It is mostly one effect.** 38 of the 40 strongest are at 20:00 Chicago over the next three hours: the evening's
  move towards or away from risk carries on, across S&P, notes, gold and yen. The 40 are not 40 discoveries.
- **It is small.** On the strongest tenth of days the move averages 1.5% to 8.3% of a day's range. One round trip
  then costs 1.7% to 6.0%. Only gold comes near three times its cost (about 5% against 1.8%).
- These are early-years numbers, found by searching those years. They are leads, not evidence.

## Scrambled links through the funnel
1,000 ideas at each frequency. "Without" is the share passing every other check of the screen.

| Fixes allowed | Passing without a link bar (10% / 30% / all days) | Link bar | Passing with it |
|---|---|---|---|
| 0 | 3.5% / 4.4% / 3.8% | 1.85 | 1.0% / 1.2% / 0.7% |
| 1 | 8.9% / 12.7% / 9.0% | 2.25 | 0.6% / 1.2% / 0.4% |
| 2 | 11.9% / 19.1% / 14.1% | 2.25 | 0.8% / 1.2% / 0.7% |
| 3 | 12.3% / 22.1% / 16.1% | 2.20 | 1.0% / 1.0% / 1.0% |

Without its own bar, up to one worthless link in five would pass the screen, because the early years both found it and
judge it.

**Outcome:** the [fake-idea run](2026-12-16-funnel-fake-ideas-result.md) allows no fixes, so the link bar is 1.85
(`LINK_BARS` in `algua/funnel/flow.py`). In the worst cell 1.2% of scrambled links pass with it, at most 1.9% with
95% confidence. The 8,400 links compared are in the trial ledger as one study.

## Limits
- The scrambled ideas enter at the link's own moment with three fixed stop and target pairs. A writer has more freedom, so
  the true share that luck gives may be somewhat higher.
- Ideas from one scramble resemble each other, so the 95% bounds, which treat them as independent, are somewhat too narrow.
