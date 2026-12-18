---
type: learning
validity: provisional
owner: venture-lead
created: "2026-12-18"
updated: "2026-12-18"
sources:
  - "../sources/2026-12-18-new-sources/findings-method.md"
  - "../sources/2026-12-18-new-sources/findings-does-not-work.md"
  - "../sources/2026-12-18-new-sources/check.md"
  - "../sources/2026-12-18-new-sources/findings-works.md"
  - "../sources/2026-12-18-new-sources/findings-mixed.md"
  - "2026-12-17-same-day-pattern-ideas-do-not-pay.md"
  - "https://github.com/its-nix/algua/blob/c9861c38529ad9edb1296308c697b50f1aa01b3a/docs/research/2026-12-16-funnel-fake-ideas-result.md"
---
# Plan a strategy's live profit at about half of a clean backtest, and treat its drawdown as a floor

**PROVISIONAL.** Drawn from outside studies read on 2026-12-18, not from an Algua test.

## Lesson

Expect a backtest's profit to shrink once it runs on new data, and more the more searching or complexity went
into it. Swings and drawdowns carry over better than profit, but live losses can still go well past the
backtest's worst. So treat the backtest's drawdown as a floor, size a funded account with a margin below its
loss limits, and treat profit as an upper bound: about half for a simple rule with a reason
behind it, a quarter or less for a rule found by searching, and nothing for fast price patterns.

## Evidence

- Published stock edges kept about 70% of their in-sample return out of sample and about 45% after
  publication (McLean and Pontiff); another study finds about half of the Sharpe ratio kept (Falck and others).
- Bank-sold systematic products had a median live Sharpe of 0.31 against 1.20 in their backtests, and 18 of
  215 matched their backtest (Suhonen and others). Across 1,726 marketed backtests, the cross-sectional slope of
  live on backtest return was 0.14, and it fell once peer benchmarks were used (Liu, 2026, unrefereed preprint).
- In 888 user-built strategies, backtest Sharpe explained under 2.5% of later Sharpe, while volatility and
  drawdown carried over much better (Wiecki and others).
- A median out-of-sample cut of about 44% across 355 maintained strategies (Quantpedia).
- Our own same-day futures ideas: the 32 retested ideas made +0.6 R per idea over five years before costs,
  against about 10 R per idea in costs (325 R over 32 ideas) ([same-day lesson](2026-12-17-same-day-pattern-ideas-do-not-pay.md)), which fits the
  "nothing for fast patterns" end.

The checker confirmed these figures against the sources (`check.md`, rows 9a to 10b).

## Limits

The haircut bands are our synthesis, not a figure any one source gives; the studies mix Sharpe ratios (Suhonen,
Quantpedia, Wiecki) with returns (McLean and Pontiff, Liu), and what they keep ranges from about 14% to 70%. Most studies are on stocks and on
products that were sold, which may decay more than a rule nobody markets. Some were read through summaries;
the log of each says which. Our screen bar of t 2.70, set on fake ideas (the 2026-12-16 fake-idea result in the Algua repository's
`docs/research`), is close to but below the t of 3 that Harvey, Liu and Zhu ask for searched results; this
lesson is about sizing and expectations, not the bar. Real-money records in the same round include falls far
larger than a funded account allows (a same-day S&P program fell 91% from its peak).
