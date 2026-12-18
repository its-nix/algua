---
type: learning
validity: provisional
owner: venture-lead
created: "2026-12-18"
updated: "2026-12-18"
sources:
  - "https://github.com/its-nix/algua/blob/c9861c38529ad9edb1296308c697b50f1aa01b3a/docs/research/2026-12-14-intraday-momentum-cost-check.md"
  - "https://github.com/its-nix/algua/blob/c9861c38529ad9edb1296308c697b50f1aa01b3a/docs/research/2026-12-13-orb-reproduction-preregistration.md"
  - "https://github.com/its-nix/algua/blob/c9861c38529ad9edb1296308c697b50f1aa01b3a/docs/research/2026-12-17-funnel-retest-result.md"
---
# Costs decide short holds: two known same-day effects were positive before costs here and lost after

**PROVISIONAL.** Learned 2026-12-14 to 2026-12-17.

## Lesson

Measure cost per trade in R before anything else, and prefer designs where it is small: a larger risk
per trade, full-size contracts or longer holds.

## Evidence

- Intraday momentum (Baltussen et al. 2021, last 30 minutes follow the day): real before costs, negative
  after costs in all 8 markets we tested.
- The 5-minute opening-range breakout (results section of its preregistration, 2026-12-13): Nasdaq had an
  edge before costs (gross t 2.64) and failed after costs (net t -0.17); the S&P failed.
- The 32 retested ideas paid 325 R of costs on 3,675 trades, about 0.09 R per trade, while their gain
  before costs was about zero.

## Limits

Some outside same-day effects are reported to survive costs (the Nasdaq trend with no target, the Tokyo 9:55
fix); none of them has been tested here yet. These are same-day tests on our research years (2010 to 2023;
the retest used 2019 to 2023). A strategy holding for days pays the same cost over a bigger move, so this
lesson points toward longer holds rather than ruling them out.
