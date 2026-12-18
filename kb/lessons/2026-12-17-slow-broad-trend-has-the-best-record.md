---
type: learning
validity: provisional
owner: venture-lead
created: "2026-12-18"
updated: "2026-12-18"
sources:
  - "../sources/2026-12-17-what-works/README.md"
  - "../sources/2026-12-17-what-works/findings-works.md"
  - "../sources/2026-12-17-what-works/logs/check-claims.md"
  - "https://github.com/its-nix/algua/blob/c9861c38529ad9edb1296308c697b50f1aa01b3a/docs/research/2026-12-14-shared-layer-reproduction.md"
---
# The best live record found is slow trend across many markets, and our 8-market version may have been too narrow

**PROVISIONAL.** Learned 2026-12-17, from outside records and our own 2026-12-08 test.

## Lesson

If Algua tests trend again, test breadth (many markets, plus carry) and slow speed, held for weeks.
Whether eight markets were too few is not proven: the fact check expects a Sharpe of only about 0.4 to 0.6
from 8 to 15 markets, and one outside rule of thumb (trend plus carry, scaled from an average
single-market Sharpe, not a measured test) puts the gain from 8 to 37 markets at only about 0.09.

## Evidence

- The longest readable live-money record found is Rob Carver's: 12 years of diversified futures trend and
  carry, 13.8% a year, Sharpe 0.80, self-reported and unaudited. Over 12 years a Sharpe of 0.80 has an
  error of about 0.33, so anything from 0.15 to 1.45 fits. Live costs matched the backtest (about 0.9% a
  year), except about 3% in 2021/22, when he changed systems. It is one record, not several.
- Our 8-market trend test failed (rerun on the shared layer, 2026-12-14): train net t 1.49 for 12-month
  trend, 1.01 at double costs and 0.81 without the 10 best sessions; the profit came from two years.
  Validation Sharpe was -0.13 (as quoted in the works findings).

## Limits

The outside record covers years Algua keeps sealed, so a trend test built from this lesson treats those
years as seen and needs a forward test.

Trend is lumpy: Carver's record has years of -14% and -16%, which is beyond a 10% funded loss limit at his
risk. It needs far more markets than we hold data for.
